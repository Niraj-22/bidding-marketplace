"""Read side of the catalogue: listing/search/sort and the product page payload."""

import re
from datetime import datetime

from app.errors import not_found
from app.security import mask_name
from app.services.bidding import min_next_bid
from app.services.closing import close_if_due, reserve_met

STOPWORDS = {
    "a", "an", "the", "and", "or", "for", "with", "under", "below", "over", "above", "less",
    "than", "more", "of", "in", "on", "to", "me", "my", "i", "want", "need", "show", "find",
    "cheap", "best", "good", "some", "any", "around", "about", "upto", "up", "rs", "inr",
}

SORTS = {
    "newest": "p.created_at DESC, p.id DESC",
    "price_asc": "display_price ASC, p.id",
    "price_desc": "display_price DESC, p.id",
    # auctions that end soonest first; fixed-price items (no end) last
    "ending_soon": "(p.end_at IS NULL), p.end_at ASC, p.id",
}

_DISPLAY_PRICE = "COALESCE(p.current_bid, p.starting_price, p.price)"
_ACTIVE = "p.status = 'active' AND (p.listing_type = 'fixed' OR p.end_at > clock_timestamp())"
_ENDED = "p.status <> 'active' OR (p.listing_type <> 'fixed' AND p.end_at <= clock_timestamp())"


def tokenize(q: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", q.lower())
    return [w for w in words if len(w) >= 2 and w not in STOPWORDS][:8]


def _like(token: str) -> str:
    return "%" + token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


async def list_products(
    conn, *, q: str | None = None, tokens: list[str] | None = None, embedding: str | None = None,
    category_id: int | None = None, listing_type: str | None = None,
    min_price: int | None = None, max_price: int | None = None,
    sort: str = "newest", status: str = "active", limit: int = 24, offset: int = 0,
) -> dict:
    """Keyword mode ranks by how many search words match title/description/tags/category.
    Semantic mode (embedding given) ranks by cosine distance. Filters apply to both."""
    toks = tokens if tokens is not None else (tokenize(q) if q else [])
    keyword_mode = bool(toks) and embedding is None

    select_params: list = []
    score_sql = "0"
    if keyword_mode:
        parts = []
        for t in toks:
            parts.append(
                "((p.title ILIKE %s OR p.description ILIKE %s "
                "OR array_to_string(p.tags, ' ') ILIKE %s OR c.name ILIKE %s)::int)"
            )
            select_params += [_like(t)] * 4
        score_sql = " + ".join(parts)
    dist_sql = "NULL::float8"
    if embedding is not None:
        dist_sql = "(p.embedding <=> %s::vector)"
        select_params.append(embedding)

    where = [_ACTIVE if status == "active" else f"({_ENDED})"]
    where_params: list = []
    if category_id:
        where.append("p.category_id = %s")
        where_params.append(category_id)
    if listing_type == "auction":
        where.append("p.listing_type IN ('auction','auction_buy_now')")
    elif listing_type:
        where.append("p.listing_type = %s")
        where_params.append(listing_type)
    if min_price is not None:
        where.append(f"{_DISPLAY_PRICE} >= %s")
        where_params.append(min_price)
    if max_price is not None:
        where.append(f"{_DISPLAY_PRICE} <= %s")
        where_params.append(max_price)

    inner = f"""
        SELECT p.id, p.title, p.listing_type, p.price, p.buy_now_price, p.starting_price,
               p.current_bid, p.bid_count, p.start_at, p.end_at, p.status, p.stock,
               p.created_at, p.featured, c.name AS category, {_DISPLAY_PRICE} AS display_price,
               ({score_sql}) AS score, {dist_sql} AS dist,
               (SELECT url FROM product_images i WHERE i.product_id = p.id
                  ORDER BY position LIMIT 1) AS image
        FROM products p JOIN categories c ON c.id = p.category_id
        WHERE {" AND ".join(where)}"""
    inner_params = select_params + where_params

    if embedding is not None:
        outer_where, order = "dist IS NOT NULL", "dist ASC, id"
    elif keyword_mode:
        outer_where = "score > 0"
        order = "score DESC, " + SORTS.get(sort, SORTS["newest"]).replace("p.", "")
    else:
        outer_where, order = "TRUE", SORTS.get(sort, SORTS["newest"]).replace("p.", "")

    rows = await (await conn.execute(
        f"SELECT * FROM ({inner}) p WHERE {outer_where} ORDER BY {order} LIMIT %s OFFSET %s",
        inner_params + [limit, offset],
    )).fetchall()
    total = (await (await conn.execute(
        f"SELECT count(*) AS n FROM ({inner}) p WHERE {outer_where}", inner_params
    )).fetchone())["n"]
    return {"items": [card(r) for r in rows], "total": total}


def card(r: dict) -> dict:
    """Compact listing payload for grid cards."""
    out = {k: r[k] for k in (
        "id", "title", "listing_type", "price", "buy_now_price", "starting_price", "current_bid",
        "bid_count", "end_at", "status", "stock", "category", "display_price", "image", "featured") if k in r}
    if r.get("dist") is not None:  # semantic search only: cosine distance, lower = closer
        out["dist"] = round(float(r["dist"]), 4)
    return out


async def categories(conn) -> list[dict]:
    """Categories with their live count and a cover picture: the first image of the most-bid listing."""
    cur = await conn.execute(
        """SELECT c.id, c.name, count(p.id) FILTER (WHERE """ + _ACTIVE + """) AS active_count,
                  (SELECT i.url FROM products p2
                     JOIN product_images i ON i.product_id = p2.id AND i.position = 0
                    WHERE p2.category_id = c.id AND p2.status = 'active'
                    ORDER BY p2.bid_count DESC, p2.id LIMIT 1) AS cover
           FROM categories c LEFT JOIN products p ON p.category_id = c.id
           GROUP BY c.id ORDER BY c.name"""
    )
    return await cur.fetchall()


async def get_product(conn, product_id: int, viewer: dict | None = None) -> dict:
    """Full product page payload. Also closes the auction lazily if its time has passed."""
    await close_if_due(conn, product_id)
    cur = await conn.execute(
        """SELECT p.id, p.title, p.description, p.specs, p.tags, p.listing_type, p.price, p.stock,
                  p.starting_price, p.reserve_price, p.min_increment, p.buy_now_price, p.start_at,
                  p.end_at, p.current_bid, p.leader_id, p.bid_count, p.status, p.seller_id,
                  p.created_at, c.id AS category_id, c.name AS category,
                  clock_timestamp() AS server_time
           FROM products p JOIN categories c ON c.id = p.category_id WHERE p.id = %s""",
        (product_id,),
    )
    p = await cur.fetchone()
    if not p:
        raise not_found("Product")
    images = await (await conn.execute(
        "SELECT url FROM product_images WHERE product_id=%s ORDER BY position", (product_id,)
    )).fetchall()
    viewer_id = viewer["id"] if viewer else None
    is_admin = bool(viewer and viewer["role"] == "admin")
    is_auction = p["listing_type"] != "fixed"
    now: datetime = p["server_time"]

    if not is_auction:
        phase = "fixed"
    elif p["status"] != "active" or now >= p["end_at"]:
        phase = "ended"
    elif now < p["start_at"]:
        phase = "scheduled"
    else:
        phase = "live"

    out = {
        "id": p["id"], "title": p["title"], "description": p["description"], "specs": p["specs"],
        "tags": p["tags"], "category": p["category"], "category_id": p["category_id"],
        "listing_type": p["listing_type"], "phase": phase, "status": p["status"],
        "images": [i["url"] for i in images], "stock": p["stock"], "price": p["price"],
        "server_time": now, "created_at": p["created_at"],
    }
    if is_auction:
        mine = None
        if viewer_id:
            row = await (await conn.execute(
                "SELECT max_amount FROM proxy_bids WHERE product_id=%s AND bidder_id=%s",
                (product_id, viewer_id))).fetchone()
            mine = row["max_amount"] if row else None
        leader_name = None
        if p["leader_id"]:
            u = await (await conn.execute("SELECT name FROM users WHERE id=%s", (p["leader_id"],))).fetchone()
            leader_name = mask_name(u["name"])
        bn_open = (p["buy_now_price"] is not None and phase == "live"
                   and (p["current_bid"] is None or p["current_bid"] < p["buy_now_price"]))
        out.update({
            "starting_price": p["starting_price"], "min_increment": p["min_increment"],
            "buy_now_price": p["buy_now_price"], "buy_now_available": bn_open,
            "start_at": p["start_at"], "end_at": p["end_at"],
            "current_bid": p["current_bid"], "bid_count": p["bid_count"],
            "min_next_bid": min_next_bid(p), "leader": leader_name,
            "is_leading": bool(viewer_id and p["leader_id"] == viewer_id),
            "has_reserve": p["reserve_price"] is not None,
            "reserve_met": reserve_met(p) if p["reserve_price"] is not None else None,
            "my_max_bid": mine,
            "is_winner": bool(viewer_id and p["status"] == "closed_sold" and p["leader_id"] == viewer_id),
        })
        if is_admin and p["seller_id"] == viewer_id:
            out["reserve_price"] = p["reserve_price"]
    out["can_edit"] = bool(is_admin and p["seller_id"] == viewer_id)
    seller = await (await conn.execute(
        "SELECT u.name, (SELECT count(*) FROM products x WHERE x.seller_id = u.id AND x.status = 'active') AS live,"
        " (SELECT count(*) FROM products x WHERE x.seller_id = u.id AND x.status = 'closed_sold') AS sold"
        " FROM users u WHERE u.id=%s", (p["seller_id"],))).fetchone()
    parts = seller["name"].split()
    out["seller"] = {
        "name": parts[0] + (f" {parts[-1][0]}." if len(parts) > 1 else ""),
        "live_listings": seller["live"], "completed_sales": seller["sold"],
        "is_you": bool(viewer_id and p["seller_id"] == viewer_id),
    }
    out["watching"] = bool(viewer_id and await (await conn.execute(
        "SELECT 1 FROM watchlist WHERE user_id=%s AND product_id=%s", (viewer_id, product_id))).fetchone())
    return out


async def list_bids(conn, product_id: int, limit: int = 50) -> list[dict]:
    cur = await conn.execute(
        """SELECT b.id, b.amount, b.is_proxy, b.created_at, u.name
           FROM bids b JOIN users u ON u.id = b.bidder_id
           WHERE b.product_id = %s ORDER BY b.amount DESC LIMIT %s""",
        (product_id, limit),
    )
    return [
        {"id": r["id"], "amount": r["amount"], "bidder": mask_name(r["name"]),
         "is_proxy": r["is_proxy"], "at": r["created_at"]}
        for r in await cur.fetchall()
    ]
