import logging
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import get_settings

log = logging.getLogger("db")

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema.sql"
_SCHEMA_LOCK_KEY = 7_204_001

_pool: AsyncConnectionPool | None = None


async def open_pool(min_size: int = 2, max_size: int = 24) -> AsyncConnectionPool:
    global _pool
    if _pool is None:
        _pool = AsyncConnectionPool(
            get_settings().database_url,
            min_size=min_size,
            max_size=max_size,
            kwargs={
                "row_factory": dict_row,
                "connect_timeout": 10,
                # Neon and Render both drop idle sockets: probe so dead ones are noticed early.
                "keepalives": 1, "keepalives_idle": 30, "keepalives_interval": 10, "keepalives_count": 3,
            },
            # Test each connection as it is handed out, so a socket the host closed while we were
            # idle is replaced instead of failing a request, and fail fast rather than queue for 30 s.
            check=AsyncConnectionPool.check_connection,
            timeout=8,
            max_idle=120,
            open=False,
        )
        await _pool.open(wait=True, timeout=30)
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def pool() -> AsyncConnectionPool:
    if _pool is None:
        raise RuntimeError("database pool is not open")
    return _pool


async def apply_schema() -> None:
    """Create tables if missing. An advisory lock keeps concurrent starters from racing."""
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    async with pool().connection() as conn:
        await conn.execute("SELECT pg_advisory_lock(%s)", (_SCHEMA_LOCK_KEY,))
        try:
            await conn.execute(sql)
            await conn.commit()
        finally:
            await conn.execute("SELECT pg_advisory_unlock(%s)", (_SCHEMA_LOCK_KEY,))
            await conn.commit()
    log.info("schema applied")


def vector_literal(vec: list[float]) -> str:
    """pgvector accepts '[0.1,0.2,...]' text, so no extra client library is needed."""
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"
