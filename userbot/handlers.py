import logging
from telethon import events, TelegramClient
from core import db, storage, notifier

logger = logging.getLogger(__name__)


def _detect_content(message) -> tuple[str, bool]:
    """Returns (content_type, is_view_once)."""
    media = message.media
    # ttl_seconds present (even if 0) means view-once / self-destructing
    is_vo = bool(media and getattr(media, "ttl_seconds", None) is not None)

    if message.photo:
        return ("view_once_photo" if is_vo else "photo"), is_vo
    if message.video or (
        message.document
        and getattr(message.document, "mime_type", "").startswith("video")
    ):
        return ("view_once_video" if is_vo else "video"), is_vo
    if message.sticker:
        return "sticker", False
    if message.voice:
        return "voice", False
    if message.audio:
        return "audio", False
    if message.document:
        return "document", False
    return "text", False


def register_handlers(client: TelegramClient, owner_id: int) -> None:

    @client.on(events.NewMessage())
    async def on_new_message(event: events.NewMessage.Event) -> None:
        try:
            msg = event.message

            chat = await event.get_chat()
            if getattr(chat, "broadcast", False):
                return

            allowed = await db.get_allowed_chats(owner_id)
            if allowed and msg.chat_id not in allowed:
                return

            chat_title = (
                getattr(chat, "title", None)
                or getattr(chat, "first_name", None)
                or str(msg.chat_id)
            )
            sender = await event.get_sender()
            content_type, is_vo = _detect_content(msg)

            logger.info(
                "New message: chat=%s (%r) msg=%s type=%s%s",
                msg.chat_id, chat_title, msg.id, content_type,
                " [view-once]" if is_vo else "",
            )

            # Save to DB immediately — so deletion events find the record
            # even if media download is still running or fails.
            await db.save_message(
                owner_user_id=owner_id,
                chat_id=msg.chat_id,
                chat_title=chat_title,
                message_id=msg.id,
                sender_id=getattr(sender, "id", None),
                sender_username=getattr(sender, "username", None),
                sender_first_name=getattr(sender, "first_name", None),
                sender_last_name=getattr(sender, "last_name", None),
                text=msg.text or "",
                content_type=content_type,
                is_view_once=is_vo,
                file_path=None,
                sent_at=msg.date,
            )
            logger.info(
                "Pre-saved: chat=%s msg=%s type=%s%s",
                msg.chat_id, msg.id, content_type,
                " [view-once]" if is_vo else "",
            )

            file_path: str | None = None
            if content_type not in ("text", "sticker"):
                logger.info("Downloading media for msg=%s type=%s…", msg.id, content_type)
                file_path = await storage.download_media(client, msg, owner_id)
                if file_path:
                    logger.info("Media saved to: %s — updating DB record", file_path)
                    await db.update_message_file(owner_id, msg.chat_id, msg.id, file_path)
                else:
                    logger.warning(
                        "Media download failed for msg=%s — notification will be text-only",
                        msg.id,
                    )

            logger.info(
                "Ready: chat=%s msg=%s type=%s%s file=%s",
                msg.chat_id, msg.id, content_type,
                " [view-once]" if is_vo else "",
                file_path or "none",
            )

            if is_vo:
                user = await db.get_user(owner_id)
                if user and user.get("bot_token") and user.get("service_chat_id"):
                    vo_row = {
                        "chat_id": msg.chat_id,
                        "chat_title": chat_title,
                        "sender_id": getattr(sender, "id", None),
                        "sender_username": getattr(sender, "username", None),
                        "sender_first_name": getattr(sender, "first_name", None),
                        "sender_last_name": getattr(sender, "last_name", None),
                        "sent_at": msg.date.isoformat(),
                        "content_type": content_type,
                        "is_view_once": True,
                        "text": msg.text or "",
                        "file_path": file_path,
                    }
                    await notifier.notify_view_once(
                        user["bot_token"], user["service_chat_id"], vo_row
                    )

        except Exception as e:
            logger.error(
                "Unhandled error in on_new_message (msg=%s): %s",
                getattr(event.message, "id", "?"), e,
                exc_info=True,
            )

    @client.on(events.MessageDeleted())
    async def on_message_deleted(event: events.MessageDeleted.Event) -> None:
        try:
            chat_id = event.chat_id
            ids = event.deleted_ids
            logger.info("Deletion event: chat_id=%s ids=%s owner=%s", chat_id, ids, owner_id)

            user = await db.get_user(owner_id)
            if not user or not user.get("bot_token") or not user.get("service_chat_id"):
                logger.warning("User %s has no bot_token/service_chat_id", owner_id)
                return

            for msg_id in ids:
                row = None
                if chat_id:
                    row = await db.find_message(owner_id, chat_id, msg_id)
                    if row is None:
                        logger.info(
                            "find_message returned None for chat=%s msg=%s — "
                            "trying id-only fallback",
                            chat_id, msg_id,
                        )
                        row = await db.find_message_by_msg_id(owner_id, msg_id)
                else:
                    row = await db.find_message_by_msg_id(owner_id, msg_id)

                if row:
                    logger.info(
                        "Found deleted msg=%s type=%s file=%s — sending notification",
                        msg_id, row.get("content_type"), row.get("file_path"),
                    )
                    await notifier.notify_deleted(user["bot_token"], user["service_chat_id"], row)
                else:
                    logger.info(
                        "Deleted msg=%s not in cache (chat_id=%s) — "
                        "was sent before monitoring started or TTL expired",
                        msg_id, chat_id,
                    )

        except Exception as e:
            logger.error("Unhandled error in on_message_deleted: %s", e, exc_info=True)
