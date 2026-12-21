import asyncio
import json
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.deps import get_conn, optional_user
from app.realtime import broadcaster
from app.services import catalogue as svc

router = APIRouter(prefix="/api", tags=["catalogue"])


@router.get("/categories")
async def categories(conn=Depends(get_conn)):
    return await svc.categories(conn)


@router.get("/products")
async def products(
    q: str | None = Query(None, max_length=200),
    category: int | None = None,
    listing_type: Literal["fixed", "auction"] | None = None,
    min_price: int | None = Query(None, ge=0),
    max_price: int | None = Query(None, ge=0),
    sort: Literal["newest", "price_asc", "price_desc", "ending_soon"] = "newest",
    status: Literal["active", "ended"] = "active",
    page: int = Query(1, ge=1),
    limit: int = Query(24, ge=1, le=60),
    conn=Depends(get_conn),
):
    res = await svc.list_products(
        conn, q=q, category_id=category, listing_type=listing_type, min_price=min_price,
        max_price=max_price, sort=sort, status=status, limit=limit, offset=(page - 1) * limit,
    )
    return {**res, "page": page, "limit": limit}


@router.get("/products/{product_id}")
async def product(product_id: int, conn=Depends(get_conn), user=Depends(optional_user)):
    return await svc.get_product(conn, product_id, user)


@router.get("/products/{product_id}/bids")
async def bids(product_id: int, conn=Depends(get_conn)):
    return await svc.list_bids(conn, product_id)


@router.get("/products/{product_id}/events")
async def events(product_id: int, request: Request):
    """Server-Sent Events: one message each time a bid lands or the auction closes."""
    q = broadcaster.subscribe(product_id)

    async def stream():
        try:
            yield "retry: 1000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"event: update\ndata: {json.dumps(payload, default=str)}\n\n"
                except TimeoutError:
                    yield ": keep-alive\n\n"  # also lets proxies see the stream is alive
        finally:
            broadcaster.unsubscribe(product_id, q)

    return StreamingResponse(
        stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
