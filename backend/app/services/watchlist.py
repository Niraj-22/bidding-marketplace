"""A buyer's saved items."""

from app.errors import AppError, not_found
from app.services.catalogue import card


async def add(conn, user_id: int, product_id: int) -> None:
    p = await (await conn.execute("SELECT seller_id FROM products WHERE id=%s", (product_id,))).fetchone()
    if not p:
        raise not_found("Product")
    if p["seller_id"] == user_id:
        raise AppError(422, "own_listing", "You cannot watch your own listing")
    await conn.execute(
        "INSERT INTO watchlist (user_id, product_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
        (user_id, product_id))


async def remove(conn, user_id: int, product_id: int) -> None:
    await conn.execute("DELETE FROM watchlist WHERE user_id=%s AND product_id=%s", (user_id, product_id))


async def list_cards(conn, user_id: int) -> list[dict]:
    rows = await (await conn.execute(
        """SELECT p.id, p.title, p.listing_type, p.price, p.buy_now_price, p.starting_price,
                  p.current_bid, p.bid_count, p.end_at, p.status, p.stock, c.name AS category,
                  COALESCE(p.current_bid, p.starting_price, p.price) AS display_price,
                  (SELECT url FROM product_images i WHERE i.product_id = p.id
                     ORDER BY position LIMIT 1) AS image
           FROM watchlist w JOIN products p ON p.id = w.product_id
           JOIN categories c ON c.id = p.category_id
           WHERE w.user_id=%s ORDER BY w.created_at DESC""", (user_id,))).fetchall()
    return [card(r) for r in rows]
