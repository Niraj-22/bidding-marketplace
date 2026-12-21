"""In-app notifications. Always written inside the caller's transaction."""

KINDS = ("outbid", "won", "lost", "listing_sold", "listing_unsold")


async def add(conn, user_id: int, kind: str, product_id: int | None, message: str) -> None:
    await conn.execute(
        "INSERT INTO notifications (user_id, product_id, kind, message) VALUES (%s,%s,%s,%s)",
        (user_id, product_id, kind, message),
    )


async def notify_outcome(conn, *, product_id: int, title: str, seller_id: int, sold: bool,
                         winner_id: int | None, price: int | None) -> None:
    """Tell the seller, the winner and everyone who lost what happened when an auction ended."""
    bidders = [r["bidder_id"] for r in await (await conn.execute(
        "SELECT DISTINCT bidder_id FROM bids WHERE product_id=%s", (product_id,))).fetchall()]
    if sold and winner_id:
        await add(conn, winner_id, "won", product_id, f"You won '{title}' for Rs {price}. Pay now in Wins.")
        await add(conn, seller_id, "listing_sold", product_id, f"'{title}' sold for Rs {price}.")
    else:
        await add(conn, seller_id, "listing_unsold", product_id,
                  f"'{title}' ended without a sale (no bids, or the reserve was not met).")
    for b in bidders:
        if b != winner_id or not sold:
            await add(conn, b, "lost", product_id,
                      f"'{title}' ended and your bid did not win." if sold
                      else f"'{title}' ended without a sale because the reserve was not met.")


async def list_for(conn, user_id: int, limit: int = 50) -> dict:
    rows = await (await conn.execute(
        """SELECT n.id, n.kind, n.message, n.product_id, n.created_at, n.read_at,
                  (SELECT url FROM product_images i WHERE i.product_id = n.product_id
                     ORDER BY position LIMIT 1) AS image
           FROM notifications n WHERE n.user_id=%s ORDER BY n.created_at DESC, n.id DESC LIMIT %s""",
        (user_id, limit))).fetchall()
    unread = (await (await conn.execute(
        "SELECT count(*) AS n FROM notifications WHERE user_id=%s AND read_at IS NULL", (user_id,)
    )).fetchone())["n"]
    return {"items": rows, "unread": unread}


async def unread_count(conn, user_id: int) -> int:
    return (await (await conn.execute(
        "SELECT count(*) AS n FROM notifications WHERE user_id=%s AND read_at IS NULL", (user_id,)
    )).fetchone())["n"]


async def mark_read(conn, user_id: int, ids: list[int] | None) -> None:
    if ids:
        await conn.execute(
            "UPDATE notifications SET read_at=clock_timestamp() WHERE user_id=%s AND id = ANY(%s) "
            "AND read_at IS NULL", (user_id, ids))
    else:
        await conn.execute(
            "UPDATE notifications SET read_at=clock_timestamp() WHERE user_id=%s AND read_at IS NULL",
            (user_id,))
