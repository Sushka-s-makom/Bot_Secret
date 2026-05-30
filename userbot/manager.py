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
async def start_user(
    self,
    tg_user_id: int,
    client: TelegramClient | None = None,
) -> bool:
    if tg_user_id in self._clients:
        logger.debug("Userbot already running for user %s", tg_user_id)
        return True

    prepared = await self._prepare_client(tg_user_id, client)
    if prepared is None:
        return False

    self._clients[tg_user_id] = prepared
    await db.update_user(tg_user_id, is_active=1)
    return True

async def replace_user(
    self,
    tg_user_id: int,
    client: TelegramClient | None = None,
) -> bool:
    prepared = await self._prepare_client(tg_user_id, client)
    if prepared is None:
        return False

    old_client = self._clients.get(tg_user_id)
    self._clients[tg_user_id] = prepared
    await db.update_user(tg_user_id, is_active=1)

    if old_client and old_client is not prepared:
        try:
            await old_client.disconnect()
        except Exception:
            pass

    logger.info("Userbot session replaced for user %s", tg_user_id)
    return True
