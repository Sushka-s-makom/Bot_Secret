import logging
from telethon import TelegramClient
from telethon.sessions import StringSession
from config import API_ID, API_HASH, SESSIONS_DIR, get_telethon_proxy
from core import db

logger = logging.getLogger(__name__)


class AuthManager:
    def __init__(self) -> None:
        # tg_user_id -> {client, phone, phone_code_hash}
        self._pending: dict[int, dict] = {}

    def _session_path(self, tg_user_id: int) -> str:
        return str(SESSIONS_DIR / str(tg_user_id))

    async def request_code(self, tg_user_id: int, phone: str) -> dict:
        await self.cancel(tg_user_id)

        client = TelegramClient(
            self._session_path(tg_user_id), API_ID, API_HASH,
            proxy=get_telethon_proxy(),
        )
        await client.connect()

        try:
            sent = await client.send_code_request(phone)
        except Exception:
            await client.disconnect()
            raise

        self._pending[tg_user_id] = {
            "client": client,
            "phone": phone,
            "phone_code_hash": sent.phone_code_hash,
        }
        code_type = sent.type.__class__.__name__
        logger.info(
            "OTP requested for user %s (phone=%s, type=%s, timeout=%s)",
            tg_user_id,
            phone,
            code_type,
            getattr(sent, "timeout", None),
        )
        return {
            "type": code_type,
            "timeout": getattr(sent, "timeout", None),
            "next_type": sent.next_type.__class__.__name__ if sent.next_type else None,
        }

    async def verify_code(self, tg_user_id: int, code: str) -> None:
        pending = self._pending[tg_user_id]
        await pending["client"].sign_in(
            phone=pending["phone"],
            code=code,
            phone_code_hash=pending["phone_code_hash"],
        )
        await self._finalize(tg_user_id, pending["phone"])

    async def verify_2fa(self, tg_user_id: int, password: str) -> None:
        pending = self._pending[tg_user_id]
        await pending["client"].sign_in(password=password)
        await self._finalize(tg_user_id, pending["phone"])

    async def auth_via_string_session(self, tg_user_id: int, session_string: str) -> None:
        await self.cancel(tg_user_id)

        client = TelegramClient(
            StringSession(session_string), API_ID, API_HASH,
            proxy=get_telethon_proxy(),
        )
        await client.connect()

        try:
            if not await client.is_user_authorized():
                raise ValueError("Сессия недействительна или устарела.")
            me = await client.get_me()
            if getattr(me, "bot", False):
                raise ValueError(
                    "Это StringSession бота. Нужна сессия пользовательского аккаунта, "
                    "полученная через вход по номеру телефона."
                )
        except Exception:
            await client.disconnect()
            raise

        await client.disconnect()

        phone = getattr(me, "phone", None) or "unknown"
        # Store the string in DB; manager uses StringSession when starting this user.
        await db.update_user(
            tg_user_id,
            phone=phone,
            session_string=session_string,
            session_file=None,
        )
        logger.info("StringSession auth complete for user %s (phone=%s)", tg_user_id, phone)

    async def _finalize(self, tg_user_id: int, phone: str) -> None:
        session_file = self._session_path(tg_user_id) + ".session"
        await db.update_user(tg_user_id, phone=phone, session_file=session_file)
        logger.info("Auth complete for user %s", tg_user_id)

    def pop_client(self, tg_user_id: int) -> TelegramClient | None:
        pending = self._pending.pop(tg_user_id, None)
        return pending["client"] if pending else None

    async def cancel(self, tg_user_id: int) -> None:
        pending = self._pending.pop(tg_user_id, None)
        if pending:
            try:
                await pending["client"].disconnect()
            except Exception:
                pass
