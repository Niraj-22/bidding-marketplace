import asyncio

from fastapi import APIRouter, Depends

from app.config import get_settings
from app.deps import admin_user, get_conn
from app.errors import AppError
from app.schemas import ProductIn
from app.services import admin as svc
from app.services.catalogue import get_product

router = APIRouter(prefix="/api/admin", tags=["admin"])
_background: set[asyncio.Task] = set()  # keeps background tasks alive until they finish


@router.get("/products")
async def my_listings(conn=Depends(get_conn), user=Depends(admin_user)):
    return await svc.list_own(conn, user["id"])


@router.post("/products", status_code=201)
async def create(body: ProductIn, conn=Depends(get_conn), user=Depends(admin_user)):
    pid = await svc.create_product(conn, user["id"], body)
    await _reindex(conn, pid)
    return await get_product(conn, pid, user)


@router.put("/products/{product_id}")
async def update(product_id: int, body: ProductIn, conn=Depends(get_conn), user=Depends(admin_user)):
    await svc.update_product(conn, user, product_id, body)
    await _reindex(conn, product_id)
    return await get_product(conn, product_id, user)


@router.get("/reseed/status")
async def reseed_status(conn=Depends(get_conn), _=Depends(admin_user)):
    """Seconds into the last reset at which each phase finished, plus the other database sessions
    (state, wait and age only, never their data) so a lock that stalls a reset can be seen."""
    from app.seed import PROGRESS

    cur = await conn.execute(
        "SELECT pid, state, wait_event_type, wait_event, "
        "round(extract(epoch FROM now() - xact_start)::numeric, 1) AS xact_age_s, "
        "left(regexp_replace(query, '\\s+', ' ', 'g'), 60) AS query "
        "FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid() "
        "ORDER BY xact_start NULLS LAST")
    return {"phases": PROGRESS, "background_tasks": len(_background), "sessions": await cur.fetchall()}


@router.post("/reseed")
async def reseed(_=Depends(admin_user), conn=Depends(get_conn)):
    """Wipe and re-seed the demo catalogue so the live auctions end within minutes again."""
    if not get_settings().allow_reseed:
        raise AppError(403, "reseed_disabled", "Resetting demo data is disabled on this server")
    from app.seed import index_products, seed

    # The admin check above read `users` on this request's own connection and left that transaction
    # open until the response. The reset TRUNCATEs `users`, which needs an exclusive lock, so it
    # waited on this very request forever. End the transaction first.
    if conn is not None:
        await conn.commit()

    await seed(reset=True, index=False)  # the catalogue is usable the moment this returns
    # Embeddings take seconds on a small host, so they run after the reply instead of holding
    # the request open (a long request is what the proxy turns into a 502).
    task = asyncio.create_task(index_products(), name="reseed-index")
    _background.add(task)
    task.add_done_callback(_background.discard)
    return {"ok": True}


async def _reindex(conn, product_id: int) -> None:
    """Keep the semantic-search vector fresh. Best effort: a down embedder never blocks a save."""
    try:
        from app.ai.indexing import index_product

        await index_product(conn, product_id)
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger("admin").warning("embedding skipped for product %s", product_id, exc_info=True)
