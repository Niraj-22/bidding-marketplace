"""Background task that closes auctions at their end time (server clock)."""

import asyncio
import logging

from app import db
from app.config import get_settings
from app.services.closing import close_due_auctions

log = logging.getLogger("closer")


async def run_closer() -> None:
    interval = get_settings().closer_interval_seconds
    while True:
        try:
            async with db.pool().connection() as conn:
                await close_due_auctions(conn)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("closer sweep failed")
        await asyncio.sleep(interval)
