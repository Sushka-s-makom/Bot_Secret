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

    async def start_user(
        self,
        tg_user_id: int,
        client: TelegramClient | None = None,
    ) -> bool:
        if tg_user_id in self._clients:
            logger.debug("Userbot already running for user %s", tg_user_id)
            return True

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
                return False

        try:
            if not await client.is_user_authorized():
                logger.warning("Session expired for user %s — marking inactive", tg_user_id)
                await db.update_user(tg_user_id, is_active=0)
                await client.disconnect()
                return False
        except Exception as e:
            logger.error("Auth check failed for user %s: %s", tg_user_id, e)
            return False

        register_handlers(client, tg_user_id)

        # Fetch dialogs so Telegram starts pushing updates for ALL chats.
        # Without this, a fresh session only receives updates from chats
        # that Telegram considers "recently active" for this session.
        try:
            dialogs = await client.get_dialogs(limit=None)
            logger.info(
                "Userbot started for user %s — subscribed to %d chat(s)",
                tg_user_id, len(dialogs),
            )
        except Exception as e:
            logger.warning("get_dialogs failed for user %s: %s", tg_user_id, e)

        # Log which account the session belongs to
        try:
            me = await client.get_me()
            logger.info(
                "Userbot identity: id=%s name=%s %s phone=%s",
                me.id,
                me.first_name or "",
                me.last_name or "",
                me.phone,
            )
        except Exception:
            pass

        self._clients[tg_user_id] = client
        await db.update_user(tg_user_id, is_active=1)
        return True

    async def stop_user(self, tg_user_id: int) -> None:
        client = self._clients.pop(tg_user_id, None)
        if client:
            try:
                await client.disconnect()
            except Exception:
                pass
        await db.update_user(tg_user_id, is_active=0)
        logger.info("Userbot stopped for user %s", tg_user_id)

    async def stop_all(self) -> None:
        for uid in list(self._clients):
            await self.stop_user(uid)

    def is_running(self, tg_user_id: int) -> bool:
        return tg_user_id in self._clients

    def running_count(self) -> int:
        return len(self._clients)
