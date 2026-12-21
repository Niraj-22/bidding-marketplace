"""Price and bid guidance, grounded in real comparables.

Buyer view : is the current bid low / fair / high against similar items?
Seller view: what starting price (and reserve) should a new listing use?

Grounding: the comparables (finished auctions with their final price, plus fixed-price items)
are fetched from the database by embedding similarity and handed to the model with their ids.
The statistics (median, quartiles) are computed here, in code. The model explains and decides
using only those rows; any comparable id it cites that we did not supply is rejected. If the model
is down or its output is invalid, the same statistics produce a verdict by rule and the response
says so (`source: "statistics"`), so guidance never silently becomes hard-coded text.
"""

import logging
import statistics
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.ai.base import AIUnavailable, complete_json, get_embedder
from app.db import vector_literal
from app.errors import AppError, not_found

log = logging.getLogger("ai.guidance")

# Another category only counts as comparable if it is genuinely close. Measured on this catalogue:
# true look-alikes (two watches) sit at ~0.13-0.14, unrelated items at >= 0.37.
CROSS_CATEGORY_MAX_DISTANCE = 0.30


class BidGuidance(BaseModel):
    verdict: Literal["low", "fair", "high"]
    suggested_max_bid: int | None = Field(default=None, ge=0)
    reasoning: list[str] = Field(min_length=1, max_length=5)
    comparable_ids: list[int] = Field(default_factory=list, max_length=10)

    @field_validator("reasoning")
    @classmethod
    def _short(cls, v):
        return [r.strip()[:300] for r in v if r.strip()]


class StartGuidance(BaseModel):
    suggested_start: int = Field(gt=0)
    suggested_reserve: int | None = Field(default=None, gt=0)
    reasoning: list[str] = Field(min_length=1, max_length=5)
    comparable_ids: list[int] = Field(default_factory=list, max_length=10)


MIN_COMPARABLES = 3


async def find_comparables(conn, *, category_id: int, vec: str | None, exclude_id: int | None,
                           limit: int = 6) -> list[dict]:
    """Finished auctions (final price) and fixed-price items that are genuinely similar.

    Close = embedding distance <= CROSS_CATEGORY_MAX_DISTANCE, whatever the category. If that leaves
    fewer than MIN_COMPARABLES, the nearest same-category items top it up, flagged `weak` so the
    model (and the UI) treat them as weaker evidence. Without embeddings: same category only."""
    cur = await conn.execute(
        """SELECT p.id, p.title, p.listing_type, p.status,
                  CASE WHEN p.listing_type = 'fixed' THEN p.price ELSE p.current_bid END AS price,
                  CASE WHEN p.listing_type = 'fixed' THEN 'fixed price'
                       ELSE 'finished auction' END AS kind,
                  (p.category_id = %(cat)s) AS same_category,
                  CASE WHEN %(vec)s::text IS NULL OR p.embedding IS NULL THEN NULL
                       ELSE p.embedding <=> %(vec)s::vector END AS dist
           FROM products p
           WHERE (%(exclude)s::bigint IS NULL OR p.id <> %(exclude)s)
             AND ((p.listing_type = 'fixed' AND p.status = 'active')
                  OR p.status = 'closed_sold')
             AND (CASE WHEN p.listing_type = 'fixed' THEN p.price ELSE p.current_bid END) IS NOT NULL
             AND (p.category_id = %(cat)s
                  OR (%(vec)s::text IS NOT NULL AND p.embedding IS NOT NULL
                      AND p.embedding <=> %(vec)s::vector <= %(near)s))
           ORDER BY dist NULLS LAST, p.id
           LIMIT 12""",
        {"cat": category_id, "vec": vec, "exclude": exclude_id,
         "near": CROSS_CATEGORY_MAX_DISTANCE},
    )
    rows = await cur.fetchall()
    for r in rows:
        r["dist"] = None if r["dist"] is None else round(float(r["dist"]), 3)
        r["weak"] = False
    close = [r for r in rows if r["dist"] is None or r["dist"] <= CROSS_CATEGORY_MAX_DISTANCE]
    if len(close) < MIN_COMPARABLES:
        extra = [r for r in rows if r not in close and r["same_category"]]
        for r in extra[: MIN_COMPARABLES - len(close)]:
            r["weak"] = True
            close.append(r)
    return close[:limit]


def price_stats(comps: list[dict]) -> dict | None:
    prices = sorted(c["price"] for c in comps)
    if not prices:
        return None
    if len(prices) >= 4:
        q = statistics.quantiles(prices, n=4, method="inclusive")
        p25, p75 = q[0], q[2]
    else:
        p25, p75 = prices[0], prices[-1]
    return {"n": len(prices), "median": round(statistics.median(prices)), "p25": round(p25),
            "p75": round(p75), "min": prices[0], "max": prices[-1]}


def _comps_block(comps: list[dict]) -> str:
    return "\n".join(
        f"- id {c['id']}: {c['title']} ({c['kind']}) Rs {c['price']}"
        + (" [weaker match]" if c.get("weak") else "") for c in comps)


def _round_price(x: float) -> int:
    step = 500 if x >= 10000 else 100
    return max(step, int(round(x / step) * step))


# ---------------------------------------------------------------- buyer: is this bid fair?

BID_SYSTEM = (
    "You advise a bidder in an online auction. Judge whether the CURRENT price is low, fair or "
    "high compared with the comparable items provided. Use ONLY the comparables and statistics "
    "given; do not use outside knowledge of market prices. Items on a different category or "
    "with a very different description are weaker evidence. Give 2-4 short reasons, each citing "
    "real rupee figures from the data. 'comparable_ids' must be ids from the list. "
    "'suggested_max_bid' is a sensible ceiling in rupees (an integer), or null."
)


def bid_prompts(title: str, description: str, current: int, bid_count: int,
                comps: list[dict], stats: dict) -> tuple[str, str]:
    user = (f"Item: {title}\nDescription: {description[:400]}\n"
            f"Current price: Rs {current} ({bid_count} bids so far)\n"
            f"Comparable items:\n{_comps_block(comps)}\n"
            f"Statistics over the comparables: median Rs {stats['median']}, "
            f"25th percentile Rs {stats['p25']}, 75th percentile Rs {stats['p75']}.")
    return BID_SYSTEM, user



async def bid_guidance(conn, product_id: int) -> dict:
    p = await (await conn.execute(
        """SELECT p.id, p.title, p.description, p.category_id, p.listing_type, p.current_bid,
                  p.starting_price, p.min_increment, p.status, p.bid_count, p.reserve_price,
                  (p.embedding IS NOT NULL) AS has_vec,
                  (SELECT embedding::text FROM products WHERE id = p.id) AS vec
           FROM products p WHERE p.id=%s""", (product_id,))).fetchone()
    if not p:
        raise not_found("Product")
    if p["listing_type"] == "fixed":
        raise AppError(422, "not_an_auction", "Bid guidance applies to auctions")
    current = p["current_bid"] if p["current_bid"] is not None else p["starting_price"]
    comps = await find_comparables(conn, category_id=p["category_id"], vec=p["vec"], exclude_id=p["id"])
    stats = price_stats(comps)
    base = {"product_id": p["id"], "current_price": current, "bids_so_far": p["bid_count"],
            "comparables": comps, "stats": stats}
    if not stats:
        return {**base, "verdict": None, "source": "none", "suggested_max_bid": None,
                "reasoning": ["There are no comparable sales in the catalogue yet."]}

    system, user = bid_prompts(p["title"], p["description"], current, p["bid_count"], comps, stats)
    try:
        g = await complete_json("bid_guidance", [{"role": "system", "content": system},
                                                 {"role": "user", "content": user}], BidGuidance)
        valid_ids = {c["id"] for c in comps}
        if any(i not in valid_ids for i in g.comparable_ids):
            raise AIUnavailable("model cited a comparable that was not provided")
        return {**base, "verdict": g.verdict, "source": "ai",
                "suggested_max_bid": g.suggested_max_bid, "reasoning": g.reasoning,
                "cited_ids": g.comparable_ids}
    except AIUnavailable as e:
        log.info("bid guidance falling back to statistics: %s", e)
        verdict = "low" if current < stats["p25"] else "high" if current > stats["p75"] else "fair"
        rel = {"low": "below", "fair": "within", "high": "above"}[verdict]
        return {**base, "verdict": verdict, "source": "statistics", "suggested_max_bid": stats["p75"],
                "reasoning": [
                    f"Computed from {stats['n']} comparable items (the AI explanation is unavailable).",
                    f"The current price of Rs {current} is {rel} the typical range "
                    f"Rs {stats['p25']} to Rs {stats['p75']} (median Rs {stats['median']})."],
                "cited_ids": []}


# ---------------------------------------------------------------- seller: where should I start?

async def start_price_guidance(conn, *, title: str, description: str, category_id: int,
                               exclude_id: int | None = None) -> dict:
    vec = None
    try:
        vec = vector_literal(await get_embedder().embed_query(f"{title}. {description}"[:600]))
    except AIUnavailable:
        pass
    comps = await find_comparables(conn, category_id=category_id, vec=vec, exclude_id=exclude_id)
    stats = price_stats(comps)
    base = {"comparables": comps, "stats": stats}
    if not stats:
        return {**base, "source": "none", "suggested_start": None, "suggested_reserve": None,
                "reasoning": ["No comparable listings yet, so no suggestion can be made."]}

    system = (
        "You advise a seller choosing the STARTING price of an auction. Typical practice: start low "
        "enough (about 40-65% of the expected final price) to attract bids, and set a reserve near "
        "the expected final price if the item is valuable. Use ONLY the comparables given, never "
        "outside knowledge. Give 2-4 short reasons citing rupee figures from the data. "
        "'comparable_ids' must come from the list. Prices are integers in rupees."
    )
    user = (f"New listing: {title}\nDescription: {description[:400]}\n"
            f"Comparable items:\n{_comps_block(comps)}\n"
            f"Statistics: median Rs {stats['median']}, 25th percentile Rs {stats['p25']}, "
            f"75th percentile Rs {stats['p75']}.")
    try:
        g = await complete_json("start_price", [{"role": "system", "content": system},
                                                {"role": "user", "content": user}], StartGuidance)
        if any(i not in {c["id"] for c in comps} for i in g.comparable_ids):
            raise AIUnavailable("model cited a comparable that was not provided")
        if g.suggested_start > stats["max"] * 2:
            raise AIUnavailable("suggested start is implausibly high")
        return {**base, "source": "ai", "suggested_start": g.suggested_start,
                "suggested_reserve": g.suggested_reserve, "reasoning": g.reasoning}
    except AIUnavailable as e:
        log.info("start price falling back to statistics: %s", e)
        start = _round_price(stats["median"] * 0.55)
        return {**base, "source": "statistics", "suggested_start": start,
                "suggested_reserve": _round_price(stats["median"] * 0.9),
                "reasoning": [
                    f"Computed from {stats['n']} comparable items (the AI explanation is unavailable).",
                    f"Median comparable price is Rs {stats['median']}; starting near 55% of it "
                    f"(Rs {start}) invites early bids, with a reserve near 90% of the median."]}
