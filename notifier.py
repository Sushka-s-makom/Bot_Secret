import logging
from datetime import datetime, timezone
from config import SERVICE_CHAT_ID

logger = logging.getLogger(__name__)


def _format_sender(row) -> str:
    parts = [row["first_name"] or "", row["last_name"] or ""]
    name = " ".join(p for p in parts if p).strip() or "Неизвестный"
    if row["username"]:
        name += f" (@{row['username']})"
    if row["user_id"]:
        name += f" [id: {row['user_id']}]"
    return name


def _format_sent_at(row) -> str:
    try:
        dt = datetime.fromisoformat(row["sent_at"])
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    except Exception:
        return row["sent_at"]


async def notify_deleted(client, row) -> None:
    sender = _format_sender(row)
    sent_at = _format_sent_at(row)
    content_type = row["content_type"]

    lines = [
        "Сообщение удалено",
        f"Автор: {sender}",
        f"Отправлено: {sent_at}",
        f"Тип контента: {content_type}",
    ]
    if row["text"]:
        lines.append(f"Текст: {row['text']}")

    caption = "\n".join(lines)

    file_path = row["file_path"]
    if file_path and content_type in ("photo", "document", "video", "voice", "audio"):
        try:
            await client.send_file(SERVICE_CHAT_ID, file_path, caption=caption)
            return
        except Exception as e:
            logger.warning("Could not send file to service chat: %s", e)

    try:
        await client.send_message(SERVICE_CHAT_ID, caption)
    except Exception as e:
        logger.error("Failed to send notification to service chat: %s", e)



