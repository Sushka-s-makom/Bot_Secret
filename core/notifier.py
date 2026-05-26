import logging
import os
from datetime import datetime, timezone
from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from config import PROXY_URL

logger = logging.getLogger(__name__)

_bot_cache: dict[str, Bot] = {}

def _make_session() -> AiohttpSession:
    if PROXY_URL:
        from aiohttp_socks import ProxyConnector
        return AiohttpSession(connector=ProxyConnector.from_url(PROXY_URL))
    return AiohttpSession()

def _get_bot(token: str) -> Bot:
    if token not in _bot_cache:
        _bot_cache[token] = Bot(
            token=token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
            session=_make_session(),
        )
    return _bot_cache[token]
def _format_sender(row: dict) -> str:
    first = row.get("sender_first_name") or ""
    last = row.get("sender_last_name") or ""
    name = f"{first} {last}".strip() or "Неизвестный"
    if row.get("sender_username"):
        name += f" · @{row['sender_username']}"
    return name

def _format_time(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.strftime("%d.%m.%Y в %H:%M UTC")
    except Exception:
        return iso

def _format_chat(row: dict) -> str:
    title = row.get("chat_title")
    chat_id = row.get("chat_id")
    if title and str(title) != str(chat_id):
        return f"{title} (<code>{chat_id}</code>)"
    return f"<code>{chat_id}</code>"
_TYPE_ICON = {
    "photo":            "📷",
    "view_once_photo":  "👁",
    "video":            "🎥",
    "view_once_video":  "👁",
    "voice":            "🎤",
    "audio":            "🎵",
    "document":         "📎",
    "sticker":          "🎭",
    "text":             "💬",
}

_TYPE_LABEL = {
    "photo":            "Фото",
    "view_once_photo":  "Исчезающее фото",
    "video":            "Видео",
    "view_once_video":  "Исчезающее видео",
    "voice":            "Голосовое",
    "audio":            "Аудио",
    "document":         "Файл",
    "sticker":          "Стикер",
    "text":             "Текст",
}

def _build_caption(row: dict, header: str, icon: str) -> str:
    ct = row.get("content_type", "text")
    type_icon = _TYPE_ICON.get(ct, "📄")
    type_label = _TYPE_LABEL.get(ct, ct)

    lines = [f"{icon} <b>{header}</b>", ""]

    sender_id = row.get("sender_id")
    sender_line = _format_sender(row)
    if sender_id:
        sender_line += f" · <code>{sender_id}</code>"
    lines.append(f"👤 <b>Автор:</b> {sender_line}")

    if row.get("chat_id"):
        lines.append(f"💬 <b>Чат:</b> {_format_chat(row)}")

    lines.append(f"🕐 <b>Время:</b> {_format_time(row['sent_at'])}")
    lines.append(f"{type_icon} <b>Тип:</b> {type_label}")

    if row.get("text"):
        text = row["text"]
        if len(text) > 300:
            text = text[:297] + "…"
        lines.append(f"\n✏️ {text}")

    return "\n".join(lines)
