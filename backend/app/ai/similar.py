"""Similar items: nearest neighbours by embedding. No LLM involved, so it works offline."""

from app.errors import not_found
from app.services.catalogue import card


async def similar_items(conn, product_id: int, limit: int = 6) -> list[dict]:
    ref = await (await conn.execute(
        "SELECT category_id, embedding IS NOT NULL AS has_vec FROM products WHERE id=%s", (product_id,)
    )).fetchone()
    if not ref:
        raise not_found("Product")
    if not ref["has_vec"]:
        return []
    cur = await conn.execute(
        """SELECT p.id, p.title, p.listing_type, p.price, p.buy_now_price, p.starting_price,
                  p.current_bid, p.bid_count, p.end_at, p.status, p.stock, c.name AS category,
                  COALESCE(p.current_bid, p.starting_price, p.price) AS display_price,
                  (p.embedding <=> (SELECT embedding FROM products WHERE id = %(id)s)) AS dist,
                  (SELECT url FROM product_images i WHERE i.product_id = p.id
                     ORDER BY position LIMIT 1) AS image
           FROM products p JOIN categories c ON c.id = p.category_id
           WHERE p.id <> %(id)s AND p.embedding IS NOT NULL AND p.status = 'active'
             AND (p.listing_type = 'fixed' OR p.end_at > clock_timestamp())
           ORDER BY (p.category_id <> %(cat)s), dist   -- same category first, then closest
           LIMIT %(limit)s""",
        {"id": product_id, "cat": ref["category_id"], "limit": limit},
    )
    return [card(r) for r in await cur.fetchall()]
