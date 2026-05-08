import os
import asyncio
import logging
from config import MEDIA_DIR

logger = logging.getLogger(__name__)


async def download_media(client, message, owner_id: int) -> str | None:
    """Download media to MEDIA_DIR. Returns local path or None on failure."""
    base = MEDIA_DIR / f"{owner_id}_{message.chat_id}_{message.id}"
    logger.info(
        "download_media: msg_id=%s chat_id=%s base=%s media_type=%s",
        message.id, message.chat_id, base, type(message.media).__name__,
    )
    try:
        # Telethon appends the correct extension automatically.
        # For view-once media this is the key moment — we download before Telegram marks it viewed.
        path = await asyncio.wait_for(
            client.download_media(message, file=str(base)),
            timeout=60.0,
        )
        logger.info("download_media: result path=%s", path)
        return path
    except asyncio.TimeoutError:
        logger.warning("Media download timed out after 60 s (msg_id=%s)", message.id)
        return None
    except Exception as e:
        logger.warning("Media download failed (msg_id=%s): %s", message.id, e, exc_info=True)
        return None


def remove_file(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except Exception as e:
        logger.warning("Could not remove file %s: %s", path, e)
