import asyncio
import logging
from config import CLEANUP_INTERVAL_HOURS
from core.db import delete_expired
from core.storage import remove_file

logger = logging.getLogger(__name__)


async def run_cleanup_loop() -> None:
    while True:
        await asyncio.sleep(CLEANUP_INTERVAL_HOURS * 3600)
        try:
            stale_files = await delete_expired()
            for path in stale_files:
                remove_file(path)
            logger.info(
                "Cleanup: removed %d expired record(s) and media file(s)",
                len(stale_files),
            )
        except Exception as e:
            logger.error("Cleanup error: %s", e)
