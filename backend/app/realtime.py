"""Live updates over Server-Sent Events, fed by Postgres LISTEN/NOTIFY.

Why SSE: bid updates flow one way (server -> browser), SSE reconnects by itself, works through
plain HTTP proxies and needs no extra infrastructure. Why LISTEN/NOTIFY underneath: every API
process hears every committed bid, so it keeps working with several workers behind a load
balancer (an in-memory pub/sub would only reach clients on the same process).
"""

import asyncio
import json
import logging

import psycopg

from app.config import get_settings
from app.services.events import CHANNEL

log = logging.getLogger("realtime")


class Broadcaster:
    def __init__(self) -> None:
        self._subs: dict[int, set[asyncio.Queue]] = {}
        self._task: asyncio.Task | None = None

    def subscribe(self, product_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subs.setdefault(product_id, set()).add(q)
        return q

    def unsubscribe(self, product_id: int, q: asyncio.Queue) -> None:
        subs = self._subs.get(product_id)
        if subs:
            subs.discard(q)
            if not subs:
                self._subs.pop(product_id, None)

    def _publish(self, payload: dict) -> None:
        for q in list(self._subs.get(payload.get("product_id"), ())):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass  # a stalled client just misses events; it resyncs on its next fetch

    async def _listen_forever(self) -> None:
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(
                    get_settings().database_url, autocommit=True
                ) as conn:
                    await conn.execute(f"LISTEN {CHANNEL}")
                    log.info("listening on %s", CHANNEL)
                    async for note in conn.notifies():
                        try:
                            self._publish(json.loads(note.payload))
                        except (ValueError, TypeError):
                            log.warning("bad notification payload")
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("listener lost its connection, retrying")
                await asyncio.sleep(1)

    def start(self) -> None:
        self._task = asyncio.create_task(self._listen_forever(), name="pg-listener")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass


broadcaster = Broadcaster()
