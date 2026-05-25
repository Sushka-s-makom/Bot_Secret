import os
import asyncio
import logging
from config import MEDIA_DIR

logger = logging.getLogger(__name__)

async def download_media(client, message, owner_id: int) -> str | None:
    """Download media to MEDIA_DIR. Returns local path or None on failure."""
    base = MEDIA_DIR / f"{owner_id}_{message.chat_id}_{message.id}"
    try:
        path = await asyncio.wait_for(
            client.download_media(message, file=str(base)),
            timeout=60.0,
        )
        return path
    except asyncio.TimeoutError:
        logger.warning("Media download timed out after 60 s (msg_id=%s)", message.id)
        return None
    except Exception as e:
        logger.warning("Media download failed (msg_id=%s): %s", message.id, e, exc_info=True)
        return None
