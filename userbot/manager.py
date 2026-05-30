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


async def _prepare_client(
        self,
        tg_user_id: int,
        client: TelegramClient | None = None,
) -> TelegramClient | None:
    if client is None:
        user = await db.get_user(tg_user_id)
        if user and user.get("session_string"):
            session = StringSession(user["session_string"])
        else:
            session = str(SESSIONS_DIR / str(tg_user_id))
        client = TelegramClient(session, API_ID, API_HASH, proxy=get_telethon_proxy())
        try:
            await client.connect()
        except Exception as e:
            logger.error("Connection failed for user %s: %s", tg_user_id, e)
            return None

    try:
        if not await client.is_user_authorized():
            logger.warning("Session expired for user %s — marking inactive", tg_user_id)
            await db.update_user(tg_user_id, is_active=0)
            await client.disconnect()
            return None
    except Exception as e:
        logger.error("Auth check failed for user %s: %s", tg_user_id, e)
        return None

    register_handlers(client, tg_user_id)

    try:
        dialogs = await client.get_dialogs(limit=None)
        logger.info(
            "Userbot started for user %s — subscribed to %d chat(s)",
            tg_user_id, len(dialogs),
        )
    except Exception as e:
        logger.warning("get_dialogs failed for user %s: %s", tg_user_id, e)

    return client

async def stop_user(self, tg_user_id: int) -> None:
    if tg_user_id in self._clients:
        client = self._clients[tg_user_id]
        try:
            await client.disconnect()
        except Exception:
            pass
        del self._clients[tg_user_id]
        await db.update_user(tg_user_id, is_active=0)

async def stop_all(self) -> None:
    for client in self._clients.values():
        try:
            await client.disconnect()
        except Exception:
            pass
    self._clients.clear()

def get_client(self, tg_user_id: int) -> TelegramClient | None:
    return self._clients.get(tg_user_id)