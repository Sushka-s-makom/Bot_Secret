import logging
from aiogram import Router
from aiogram.types import ErrorEvent
from bot.handlers import start, setup, settings
from bot.handlers import callbacks

logger = logging.getLogger(__name__)

main_router = Router()
main_router.include_router(callbacks.router)
main_router.include_router(start.router)
main_router.include_router(settings.router)
main_router.include_router(setup.router)


@main_router.errors()
async def error_handler(event: ErrorEvent) -> None:
    logger.error(
        "Handler error: %s | update: %s",
        event.exception,
        event.update,
        exc_info=event.exception,
    )
