"""Shopping assistant: answers grounded in the live catalogue (retrieval-augmented generation).

Pipeline per question:
  1. embed the question and fetch the closest ACTIVE listings (keyword search if embeddings are down);
  2. give the model only those listings, each with its id, and tell it to cite ids as [#12];
  3. stream the answer token by token;
  4. at the end, send the retrieved cards and the ids that were really cited. The browser only turns a
     [#id] into a link if the id is in that verified set, so an invented item cannot be presented as real.
If the model is unavailable the user still gets the closest matches, labelled as such.
"""

import json
import logging
import re
from collections.abc import AsyncIterator

from app import db
from app.ai.base import AIUnavailable, get_embedder, get_llm
from app.db import vector_literal
from app.services import catalogue

log = logging.getLogger("ai.assistant")
TOP_K = 6
CITE = re.compile(r"[\[\u3010(]\s*#\s*(\d+)\s*[\]\u3011)]")  # [#6], [ #6 ], (#6) and the full-width form some models emit

SYSTEM = (
    "You are the shopping assistant of an online marketplace with fixed-price items and auctions. "
    "Answer ONLY from the ITEMS listed below. Refer to an item by writing its id like [#12]. "
    "Never mention an item that is not in the list and never invent prices, stock or specifications. "
    "For an auction, say it is an auction and quote the current or starting bid from the list. "
    "If nothing in the list fits, say so in one sentence and suggest how to rephrase. "
    "Write plain text only: no markdown, no bullets, no bold. Cite exactly like [#12], with no spaces. "
    "Keep it under 110 words, friendly and concrete."
)


def _fmt(card: dict, snippet: str) -> str:
    if card["listing_type"] == "fixed":
        price = f"fixed price Rs {card['price']}, {card['stock']} in stock"
    else:
        bid = f"current bid Rs {card['current_bid']}" if card["bid_count"] else f"starting bid Rs {card['starting_price']}"
        price = f"auction, {bid}, {card['bid_count']} bids" + (f", buy now Rs {card['buy_now_price']}" if card.get("buy_now_price") else "")
    return f"[#{card['id']}] {card['title']} ({card['category']}): {price}. {snippet}"


async def retrieve(conn, query: str, k: int = TOP_K) -> list[dict]:
    try:
        vec = vector_literal(await get_embedder().embed_query(query))
        res = await catalogue.list_products(conn, embedding=vec, limit=k * 2)
        items = [i for i in res["items"] if i.get("dist") is None or i["dist"] <= 0.5][:k]
    except AIUnavailable:
        items = (await catalogue.list_products(conn, q=query, limit=k))["items"]
    if not items:
        return []
    ids = [i["id"] for i in items]
    rows = await (await conn.execute(
        "SELECT id, left(description, 200) AS snippet FROM products WHERE id = ANY(%s)", (ids,))).fetchall()
    snip = {r["id"]: r["snippet"] for r in rows}
    for i in items:
        i["snippet"] = snip.get(i["id"], "")
    return items


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def answer_stream(messages: list[dict]) -> AsyncIterator[str]:
    """Server-sent events: `token` {t}, then one `done` {source, products, cited}."""
    history = [m for m in messages if m["role"] in ("user", "assistant")][-6:]
    question = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    prior_user = [m["content"] for m in history if m["role"] == "user"][-2:]
    async with db.pool().connection() as conn:  # held only for retrieval, not while the model streams
        items = await retrieve(conn, " ".join(prior_user)[:400] or question)
    cards = [{k: v for k, v in i.items() if k != "snippet"} for i in items]

    if not items:
        yield _sse("token", {"t": "I could not find anything in the catalogue that matches that. "
                                  "Try a material, a colour or a budget, for example 'a leather sofa under 50k'."})
        yield _sse("done", {"source": "ai" if get_llm().name not in ("none", "unconfigured") else "fallback",
                            "products": [], "cited": []})
        return

    listing = "\n".join(_fmt(c, i["snippet"]) for c, i in zip(cards, items))
    convo = [{"role": "system", "content": f"{SYSTEM}\n\nITEMS:\n{listing}"}, *history]
    text, sent = "", False
    try:
        async for chunk in get_llm().stream(convo):
            sent = True
            text += chunk
            yield _sse("token", {"t": chunk})
    except AIUnavailable as e:
        log.info("assistant falling back: %s", e)
        if not sent:
            yield _sse("token", {"t": "The AI assistant is not available right now, so here are the closest "
                                      "matches in the catalogue."})
            yield _sse("done", {"source": "fallback", "products": cards, "cited": []})
            return
    valid = {c["id"] for c in cards}
    cited = [int(n) for n in dict.fromkeys(CITE.findall(text)) if int(n) in valid]
    yield _sse("done", {"source": "ai", "products": cards, "cited": cited})
