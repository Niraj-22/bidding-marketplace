import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.ai import assistant, guidance, listing, search, similar
from app.ai.base import STATS, get_embedder, get_llm
from app.deps import admin_user, get_conn
from app.errors import AppError
from app.schemas import DraftIn
from app.services import catalogue

router = APIRouter(prefix="/api", tags=["ai"])

_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    """Small per-IP limit (30/min) so a public demo cannot burn the model quota."""
    ip = request.client.host if request.client else "?"
    now, q = time.monotonic(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= 30:
        raise AppError(429, "rate_limited", "Too many AI requests, try again in a minute")
    q.append(now)


class SearchIn(BaseModel):
    q: str = Field(min_length=2, max_length=300)


class PricingIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=3000)
    category_id: int


@router.get("/ai/status")
async def status():
    llm, emb = get_llm(), get_embedder()
    models = await llm.list_models() if hasattr(llm, "list_models") else []
    return {"llm": {"provider": llm.name, "model": llm.model, "available_models": models},
            "embeddings": {"provider": emb.name, "model": emb.model}, "stats": STATS}


@router.post("/ai/search", dependencies=[Depends(rate_limit)])
async def ai_search(body: SearchIn, conn=Depends(get_conn)):
    return await search.nl_search(conn, body.q.strip())


@router.get("/products/{product_id}/similar")
async def similar_items(product_id: int, conn=Depends(get_conn)):
    return await similar.similar_items(conn, product_id)


@router.get("/products/{product_id}/guidance", dependencies=[Depends(rate_limit)])
async def bid_guidance(product_id: int, conn=Depends(get_conn)):
    return await guidance.bid_guidance(conn, product_id)


@router.post("/admin/ai/pricing", dependencies=[Depends(rate_limit)])
async def seller_pricing(body: PricingIn, conn=Depends(get_conn), _=Depends(admin_user)):
    return await guidance.start_price_guidance(
        conn, title=body.title, description=body.description, category_id=body.category_id)


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=1200)


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)


@router.post("/ai/chat", dependencies=[Depends(rate_limit)])
async def chat(body: ChatIn):
    """Streamed, catalogue-grounded shopping assistant (server-sent events)."""
    if body.messages[-1].role != "user":
        raise AppError(422, "invalid_request", "The last message must come from the user")
    return StreamingResponse(
        assistant.answer_stream([m.model_dump() for m in body.messages]),
        media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/admin/ai/listing", dependencies=[Depends(rate_limit)])
async def listing_draft(body: DraftIn, conn=Depends(get_conn), _=Depends(admin_user)):
    return await listing.draft_listing(body.notes.strip(), await catalogue.categories(conn))
