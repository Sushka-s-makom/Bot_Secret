"""
local_agent.py — полностью локальный агент мониторинга (full privacy mode).

Запусти на своей машине:
    pip install telethon aiosqlite aiogram aiohttp-socks PySocks python-dotenv
    python scripts/local_agent.py

Сессия Telegram, медиафайлы и кэш сообщений хранятся ТОЛЬКО на твоей машине.
Центральный сервер не участвует ни в каком шаге.
"""

import asyncio
import logging
import os
import aiosqlite
from datetime import datetime, timedelta, timezone
from pathlib import Path
from dotenv import load_dotenv
from telethon import TelegramClient, events
from telethon.sessions import StringSession
from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import FSInputFile

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# ── конфиг (читается из .env) ──────────────────────────────────────────
API_ID          = int(os.environ["API_ID"])
API_HASH        = os.environ["API_HASH"]
SESSION_STRING  = os.environ["SESSION_STRING"]   # из scripts/gen_session.py
BOT_TOKEN       = os.environ["BOT_TOKEN"]         # токен бота уведомлений
SERVICE_CHAT_ID = int(os.environ["SERVICE_CHAT_ID"])
PROXY_URL       = os.environ.get("PROXY_URL") or None

# Через запятую, пусто = все чаты. Пример: "123456,-1001234567890"
_raw = os.environ.get("ALLOWED_CHAT_IDS", "").strip()
ALLOWED_CHAT_IDS: set[int] = {int(x) for x in _raw.split(",") if x.strip()} if _raw else set()

TTL_HOURS = int(os.environ.get("TTL_HOURS", "48"))
MEDIA_DIR = Path(os.environ.get("MEDIA_DIR", "media"))
DB_PATH   = os.environ.get("DB_PATH", "local_cache.db")

MEDIA_DIR.mkdir(exist_ok=True)
# ──────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("local_agent")


# ── база данных ────────────────────────────────────────────────────────
_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS messages (
    chat_id           INTEGER NOT NULL,
    chat_title        TEXT,
    message_id        INTEGER NOT NULL,
    sender_id         INTEGER,
    sender_username   TEXT,
    sender_first_name TEXT,
    sender_last_name  TEXT,
    text              TEXT,
    content_type      TEXT NOT NULL DEFAULT 'text',
    is_view_once      INTEGER NOT NULL DEFAULT 0,
    file_path         TEXT,
    sent_at           TEXT NOT NULL,
    expires_at        TEXT NOT NULL,
    PRIMARY KEY (chat_id, message_id)
)
"""


async def db_init() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(_CREATE_TABLE)
        await db.commit()


async def db_save(row: dict) -> None:
    expires = (datetime.now(timezone.utc) + timedelta(hours=TTL_HOURS)).isoformat()
    sent_at = row["sent_at"]
    if isinstance(sent_at, datetime):
        sent_at = sent_at.isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT OR REPLACE INTO messages
               (chat_id, chat_title, message_id, sender_id, sender_username,
                sender_first_name, sender_last_name, text, content_type, is_view_once,
                file_path, sent_at, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row["chat_id"], row.get("chat_title"), row["message_id"],
                row.get("sender_id"), row.get("sender_username"),
                row.get("sender_first_name"), row.get("sender_last_name"),
                row.get("text", ""), row["content_type"], int(row.get("is_view_once", False)),
                row.get("file_path"), sent_at, expires,
            ),
        )
        await db.commit()


async def db_update_file(chat_id: int, message_id: int, file_path: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE messages SET file_path = ? WHERE chat_id = ? AND message_id = ?",
            (file_path, chat_id, message_id),
        )
        await db.commit()


async def db_find(chat_id: int | None, message_id: int) -> dict | None:
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if chat_id:
            async with db.execute(
                "SELECT * FROM messages WHERE chat_id=? AND message_id=? AND expires_at>?",
                (chat_id, message_id, now),
            ) as c:
                row = await c.fetchone()
                if row:
                    return dict(row)
        async with db.execute(
            "SELECT * FROM messages WHERE message_id=? AND expires_at>? "
            "ORDER BY sent_at DESC LIMIT 1",
            (message_id, now),
        ) as c:
            row = await c.fetchone()
            return dict(row) if row else None


async def db_cleanup() -> None:
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT file_path FROM messages WHERE expires_at <= ?", (now,)
        ) as c:
            paths = [r[0] for r in await c.fetchall() if r[0]]
        await db.execute("DELETE FROM messages WHERE expires_at <= ?", (now,))
        await db.commit()
    for p in paths:
        try:
            os.remove(p)
        except FileNotFoundError:
            pass


# ── уведомления ────────────────────────────────────────────────────────
_TYPE_ICON = {
    "photo": "📷", "view_once_photo": "👁",
    "video": "🎥", "view_once_video": "👁",
    "voice": "🎤", "audio": "🎵",
    "document": "📎", "sticker": "🎭", "text": "💬",
}
_TYPE_LABEL = {
    "photo": "Фото", "view_once_photo": "Исчезающее фото",
    "video": "Видео", "view_once_video": "Исчезающее видео",
    "voice": "Голосовое", "audio": "Аудио",
    "document": "Файл", "sticker": "Стикер", "text": "Текст",
}


def _make_bot() -> Bot:
    if PROXY_URL:
        from aiohttp_socks import ProxyConnector
        session = AiohttpSession(connector=ProxyConnector.from_url(PROXY_URL))
    else:
        session = AiohttpSession()
    return Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        session=session,
    )


def _build_caption(row: dict, header: str, icon: str) -> str:
    ct = row.get("content_type", "text")
    first = row.get("sender_first_name") or ""
    last  = row.get("sender_last_name") or ""
    name  = f"{first} {last}".strip() or "Неизвестный"
    if row.get("sender_username"):
        name += f" · @{row['sender_username']}"
    if row.get("sender_id"):
        name += f" · <code>{row['sender_id']}</code>"

    try:
        dt = datetime.fromisoformat(row["sent_at"])
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        time_str = dt.strftime("%d.%m.%Y в %H:%M UTC")
    except Exception:
        time_str = row.get("sent_at", "")

    chat_id = row.get("chat_id")
    title   = row.get("chat_title")
    chat_str = (
        f"{title} (<code>{chat_id}</code>)"
        if title and str(title) != str(chat_id)
        else f"<code>{chat_id}</code>"
    )

    lines = [
        f"{icon} <b>{header}</b>", "",
        f"👤 <b>Автор:</b> {name}",
        f"💬 <b>Чат:</b> {chat_str}",
        f"🕐 <b>Время:</b> {time_str}",
        f"{_TYPE_ICON.get(ct, '📄')} <b>Тип:</b> {_TYPE_LABEL.get(ct, ct)}",
    ]
    if row.get("text"):
        text = row["text"]
        if len(text) > 300:
            text = text[:297] + "…"
        lines.append(f"\n✏️ {text}")
    return "\n".join(lines)


async def send_notification(bot: Bot, row: dict, header: str, icon: str) -> None:
    caption = _build_caption(row, header, icon)
    media_caption = caption[:1024] if len(caption) > 1024 else caption
    ct = row.get("content_type", "text")
    fp = row.get("file_path")

    if fp and os.path.exists(fp):
        try:
            f = FSInputFile(fp)
            if ct in ("photo", "view_once_photo"):
                await bot.send_photo(SERVICE_CHAT_ID, photo=f, caption=media_caption)
            elif ct in ("video", "view_once_video"):
                await bot.send_video(SERVICE_CHAT_ID, video=f, caption=media_caption)
            elif ct == "voice":
                await bot.send_voice(SERVICE_CHAT_ID, voice=f, caption=media_caption)
            elif ct == "audio":
                await bot.send_audio(SERVICE_CHAT_ID, audio=f, caption=media_caption)
            else:
                await bot.send_document(SERVICE_CHAT_ID, document=f, caption=media_caption)
            logger.info("Notification sent with media (%s)", ct)
            return
        except Exception as e:
            logger.warning("Media send failed: %s — falling back to text", e)

    await bot.send_message(SERVICE_CHAT_ID, text=caption)
    logger.info("Notification sent (text-only)")


# ── определение типа контента ──────────────────────────────────────────
def detect_content(msg) -> tuple[str, bool]:
    media = msg.media
    is_vo = bool(media and getattr(media, "ttl_seconds", None) is not None)
    if msg.photo:
        return ("view_once_photo" if is_vo else "photo"), is_vo
    if msg.video or (
        msg.document and getattr(msg.document, "mime_type", "").startswith("video")
    ):
        return ("view_once_video" if is_vo else "video"), is_vo
    if msg.sticker:  return "sticker", False
    if msg.voice:    return "voice", False
    if msg.audio:    return "audio", False
    if msg.document: return "document", False
    return "text", False


# ── telethon прокси ────────────────────────────────────────────────────
def get_telethon_proxy() -> dict | None:
    if not PROXY_URL:
        return None
    import socks
    from urllib.parse import urlparse
    p = urlparse(PROXY_URL)
    pt = {
        "socks5": socks.SOCKS5, "socks4": socks.SOCKS4, "http": socks.HTTP,
    }.get(p.scheme.lower(), socks.SOCKS5)
    return {
        "proxy_type": pt, "addr": p.hostname, "port": p.port,
        "username": p.username or None, "password": p.password or None, "rdns": True,
    }


# ── фоновая очистка ────────────────────────────────────────────────────
async def cleanup_loop() -> None:
    while True:
        await asyncio.sleep(3600 * 2)
        try:
            await db_cleanup()
            logger.info("Cleanup done")
        except Exception as e:
            logger.warning("Cleanup error: %s", e)


# ── main ───────────────────────────────────────────────────────────────
async def main() -> None:
    await db_init()
    bot = _make_bot()

    client = TelegramClient(
        StringSession(SESSION_STRING), API_ID, API_HASH, proxy=get_telethon_proxy()
    )
    await client.connect()

    if not await client.is_user_authorized():
        logger.error("Сессия недействительна. Сгенерируй новую: python scripts/gen_session.py")
        return

    me = await client.get_me()
    logger.info(
        "Вошёл как %s %s (id=%s, phone=%s)",
        me.first_name or "", me.last_name or "", me.id, me.phone,
    )

    @client.on(events.NewMessage())
    async def on_new_message(event: events.NewMessage.Event) -> None:
        try:
            msg  = event.message
            chat = await event.get_chat()
            if getattr(chat, "broadcast", False):
                return
            if ALLOWED_CHAT_IDS and msg.chat_id not in ALLOWED_CHAT_IDS:
                return

            chat_title = (
                getattr(chat, "title", None)
                or getattr(chat, "first_name", None)
                or str(msg.chat_id)
            )
            sender = await event.get_sender()
            ct, is_vo = detect_content(msg)

            row = {
                "chat_id": msg.chat_id, "chat_title": chat_title,
                "message_id": msg.id,
                "sender_id": getattr(sender, "id", None),
                "sender_username": getattr(sender, "username", None),
                "sender_first_name": getattr(sender, "first_name", None),
                "sender_last_name": getattr(sender, "last_name", None),
                "text": msg.text or "",
                "content_type": ct, "is_view_once": is_vo,
                "file_path": None, "sent_at": msg.date,
            }
            await db_save(row)

            file_path = None
            if ct not in ("text", "sticker"):
                base = MEDIA_DIR / f"{msg.chat_id}_{msg.id}"
                try:
                    file_path = await asyncio.wait_for(
                        client.download_media(msg, file=str(base)), timeout=60.0
                    )
                    if file_path:
                        await db_update_file(msg.chat_id, msg.id, file_path)
                except asyncio.TimeoutError:
                    logger.warning("Download timed out: msg=%s", msg.id)
                except Exception as e:
                    logger.warning("Download failed: msg=%s — %s", msg.id, e)

            if is_vo:
                vo_row = {**row, "file_path": file_path, "sent_at": msg.date.isoformat()}
                await send_notification(bot, vo_row, "Исчезающее сообщение перехвачено", "👁")

            logger.info("Saved msg=%s chat=%s type=%s", msg.id, msg.chat_id, ct)

        except Exception as e:
            logger.error("on_new_message error: %s", e, exc_info=True)

    @client.on(events.MessageDeleted())
    async def on_deleted(event: events.MessageDeleted.Event) -> None:
        try:
            for msg_id in event.deleted_ids:
                row = await db_find(event.chat_id, msg_id)
                if row:
                    await send_notification(bot, row, "Сообщение удалено", "🗑")
                    logger.info("Deletion notified: msg=%s type=%s", msg_id, row.get("content_type"))
                else:
                    logger.info("Deleted msg=%s not in cache", msg_id)
        except Exception as e:
            logger.error("on_deleted error: %s", e, exc_info=True)

    asyncio.create_task(cleanup_loop())

    dialogs = await client.get_dialogs(limit=None)
    logger.info("Подписан на %d чат(ов). Мониторинг запущен.", len(dialogs))
    logger.info("Сессия хранится только на этой машине. Сервер не задействован.")

    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
