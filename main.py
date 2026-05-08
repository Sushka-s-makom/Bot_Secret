import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from config import MASTER_BOT_TOKEN, PROXY_URL
from core.db import init_db
from core.cleanup import run_cleanup_loop
from userbot.manager import UserBotManager
from userbot.auth import AuthManager
from bot.router import main_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def _make_bot() -> Bot:
    if PROXY_URL:
        from aiohttp_socks import ProxyConnector
        connector = ProxyConnector.from_url(PROXY_URL)
        session = AiohttpSession(connector=connector)
        logger.info("Bot using proxy: %s", PROXY_URL)
    else:
        session = AiohttpSession()

    return Bot(
        token=MASTER_BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        session=session,
    )


async def main() -> None:
    await init_db()
    logger.info("Database ready")

    auth_manager = AuthManager()
    userbot_manager = UserBotManager()
    await userbot_manager.start_all_from_db()
    logger.info("Userbot manager started (%d active session(s))", userbot_manager.running_count())

    cleanup_task = asyncio.create_task(run_cleanup_loop())

    bot = _make_bot()
    dp = Dispatcher()

    dp["auth_manager"] = auth_manager
    dp["userbot_manager"] = userbot_manager

    dp.include_router(main_router)

    logger.info("Master bot polling started")
    try:
        await dp.start_polling(bot, skip_updates=True)
    finally:
        cleanup_task.cancel()
        await userbot_manager.stop_all()
        await bot.session.close()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())
