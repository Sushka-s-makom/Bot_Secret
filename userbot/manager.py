import logging
from telethon import TelegramClient
from telethon.sessions import StringSession
from config import API_ID, API_HASH, SESSIONS_DIR, get_telethon_proxy
from core import db
from userbot.handlers import register_handlers

logger = logging.getLogger(__name__)

class UserBotManager:
    def __init__(self) -> None:
        self._clients: dict[int, TelegramClient] = {}

    async def start_all_from_db(self) -> None:
        users = await db.get_all_active_users()
        for user in users:
            await self.start_user(user["tg_user_id"])

    def running_count(self) -> int:
        return len(self._clients)
