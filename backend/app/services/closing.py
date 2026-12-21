"""Closing auctions. The SERVER decides when an auction ends (database clock), never the browser.

Two triggers, same code:
  * the background closer (app/closer.py) sweeps due auctions every second;
  * close_if_due() runs lazily on any bid or page read, so correctness never depends on the
    sweep having run yet.
Both lock the product row first, so an auction is closed exactly once and a bid that arrives at
the same instant either lands before the close (and wins) or is rejected after it.
"""

import logging

from app.services import notifications
from app.services.events import log_email, notify

log = logging.getLogger("closing")


def reserve_met(product: dict) -> bool:
    bid = product["current_bid"]
    if bid is None:
        return False
    reserve = product["reserve_price"]
    return reserve is None or bid >= reserve


async def close_auction_locked(conn, p: dict) -> str:
    """Close one auction. The caller holds the row lock and runs inside a transaction."""
    if reserve_met(p):
        status = "closed_sold"
        cur = await conn.execute(
            """INSERT INTO orders (buyer_id, source, status, total, auction_product_id)
               VALUES (%s, 'auction_win', 'pending_payment', %s, %s)
               ON CONFLICT (auction_product_id) DO NOTHING RETURNING id""",
            (p["leader_id"], p["current_bid"], p["id"]),
        )
        order = await cur.fetchone()
        if order:
            await conn.execute(
                "INSERT INTO order_items (order_id, product_id, qty, unit_price) VALUES (%s,%s,1,%s)",
                (order["id"], p["id"], p["current_bid"]),
            )
            u = await (await conn.execute("SELECT email FROM users WHERE id=%s", (p["leader_id"],))).fetchone()
            log_email(u["email"], f"You won '{p['title']}' for Rs {p['current_bid']}. Pay now in My wins.")
    else:
        status = "closed_unsold"
    await conn.execute("UPDATE products SET status=%s, stock=0 WHERE id=%s", (status, p["id"]))
    await notifications.notify_outcome(
        conn, product_id=p["id"], title=p["title"], seller_id=p["seller_id"],
        sold=status == "closed_sold", winner_id=p["leader_id"] if status == "closed_sold" else None,
        price=p["current_bid"])
    await notify(
        conn,
        {"product_id": p["id"], "status": status, "current_bid": p["current_bid"],
         "bid_count": p["bid_count"], "end_at": p["end_at"]},
    )
    log.info("auction %s closed: %s", p["id"], status)
    return status


_DUE = "listing_type <> 'fixed' AND status = 'active' AND end_at <= clock_timestamp()"
_COLS = ("id, title, listing_type, reserve_price, current_bid, leader_id, bid_count, end_at, "
         "status, seller_id")


async def close_due_auctions(conn) -> int:
    """Close every auction past its end time. SKIP LOCKED lets several API processes share the
    sweep without blocking each other or closing the same auction twice."""
    closed = 0
    async with conn.transaction():
        cur = await conn.execute(f"SELECT {_COLS} FROM products WHERE {_DUE} FOR UPDATE SKIP LOCKED")
        for p in await cur.fetchall():
            await close_auction_locked(conn, p)
            closed += 1
    return closed


async def close_if_due(conn, product_id: int) -> bool:
    async with conn.transaction():
        cur = await conn.execute(
            f"SELECT {_COLS} FROM products WHERE id=%s AND {_DUE} FOR UPDATE", (product_id,)
        )
        p = await cur.fetchone()
        if p:
            await close_auction_locked(conn, p)
        return p is not None
