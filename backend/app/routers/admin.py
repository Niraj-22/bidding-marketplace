from fastapi import APIRouter, Depends

from app.deps import admin_user, get_conn
from app.schemas import ProductIn
from app.services import admin as svc
from app.services.catalogue import get_product

router = APIRouter(prefix="/api/admin", tags=["admin"])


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


async def _reindex(conn, product_id: int) -> None:
    """Keep the semantic-search vector fresh. Best effort: a down embedder never blocks a save."""
    try:
        from app.ai.indexing import index_product

        await index_product(conn, product_id)
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger("admin").warning("embedding skipped for product %s", product_id, exc_info=True)
