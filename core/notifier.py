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
