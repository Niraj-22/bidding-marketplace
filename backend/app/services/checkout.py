"""Cart, checkout and orders.

No overselling: checkout locks each product row (in id order, so two checkouts cannot deadlock),
then decrements stock with `UPDATE ... WHERE stock >= qty`. The CHECK (stock >= 0) constraint
is the backstop. Buy-Now purchases of an auction run through the same transaction and close the
auction, so a Buy-Now and a bid at the same instant are serialised by the same row lock.
"""

import logging

from app.errors import AppError, not_found
from app.services import notifications
from app.services.events import log_email, notify

log = logging.getLogger("checkout")

DECLINED_CARD_SUFFIX = "0002"  # mock gateway: a card ending 0002 is declined, anything else works


def mock_charge(card_number: str) -> None:
    digits = "".join(ch for ch in (card_number or "") if ch.isdigit())
    if len(digits) < 12:
        raise AppError(422, "payment_invalid", "Enter a valid card number (use 4242 4242 4242 4242)")
    if digits.endswith(DECLINED_CARD_SUFFIX):
        raise AppError(402, "payment_declined", "Your card was declined (mock gateway)")


async def get_cart(conn, user_id: int) -> dict:
    cur = await conn.execute(
        """SELECT p.id AS product_id, p.title, p.listing_type, p.price, p.buy_now_price, p.stock,
                  p.status, p.end_at, p.current_bid, ci.qty,
                  (SELECT url FROM product_images i WHERE i.product_id = p.id
                     ORDER BY position LIMIT 1) AS image,
                  clock_timestamp() AS now
           FROM cart_items ci JOIN products p ON p.id = ci.product_id
           WHERE ci.user_id = %s ORDER BY ci.product_id""",
        (user_id,),
    )
    items, total = [], 0
    for r in await cur.fetchall():
        fixed = r["listing_type"] == "fixed"
        unit = r["price"] if fixed else r["buy_now_price"]
        problem = None
        if fixed and r["stock"] < r["qty"]:
            problem = "Out of stock" if r["stock"] == 0 else f"Only {r['stock']} left"
        if not fixed and (r["status"] != "active" or r["now"] >= r["end_at"]):
            problem = "This auction has ended"
        elif not fixed and r["current_bid"] is not None and r["current_bid"] >= r["buy_now_price"]:
            problem = "Bidding has passed the Buy-Now price"
        items.append({
            "product_id": r["product_id"], "title": r["title"], "image": r["image"],
            "kind": "fixed" if fixed else "buy_now", "unit_price": unit, "qty": r["qty"],
            "line_total": unit * r["qty"], "stock": r["stock"] if fixed else 1, "problem": problem,
        })
        total += unit * r["qty"]
    return {"items": items, "total": total}


async def add_to_cart(conn, user_id: int, product_id: int, qty: int) -> None:
    async with conn.transaction():
        p = await (await conn.execute(
            "SELECT id, seller_id, listing_type, stock, status, start_at, end_at, current_bid, buy_now_price,"
            " clock_timestamp() AS now FROM products WHERE id=%s", (product_id,))).fetchone()
        if not p:
            raise not_found("Product")
        if p["seller_id"] == user_id:
            raise AppError(403, "own_listing", "You cannot buy your own listing")
        if p["listing_type"] == "auction":
            raise AppError(422, "bid_only", "This item is auction-only: place a bid instead")
        if p["listing_type"] == "auction_buy_now":
            qty = 1
            if p["status"] != "active" or p["now"] >= p["end_at"]:
                raise AppError(409, "auction_closed", "This auction has ended")
            if p["now"] < p["start_at"]:
                raise AppError(409, "auction_not_started", "This auction has not started yet")
            if p["current_bid"] is not None and p["current_bid"] >= p["buy_now_price"]:
                raise AppError(409, "buy_now_gone", "Bidding has passed the Buy-Now price")
        elif p["stock"] < 1:
            raise AppError(409, "out_of_stock", "Out of stock")
        await conn.execute(
            """INSERT INTO cart_items (user_id, product_id, qty) VALUES (%s,%s,%s)
               ON CONFLICT (user_id, product_id) DO UPDATE
               SET qty = CASE WHEN %s THEN 1 ELSE cart_items.qty + EXCLUDED.qty END""",
            (user_id, product_id, qty, p["listing_type"] == "auction_buy_now"),
        )


async def set_cart_qty(conn, user_id: int, product_id: int, qty: int) -> None:
    if qty <= 0:
        await conn.execute("DELETE FROM cart_items WHERE user_id=%s AND product_id=%s",
                           (user_id, product_id))
        return
    cur = await conn.execute(
        """UPDATE cart_items ci SET qty = CASE WHEN p.listing_type = 'fixed' THEN %s ELSE 1 END
           FROM products p WHERE ci.product_id = p.id AND ci.user_id=%s AND ci.product_id=%s""",
        (qty, user_id, product_id),
    )
    if cur.rowcount == 0:
        raise not_found("Cart item")


async def checkout(conn, user_id: int, card_number: str) -> dict:
    """Turn the cart into one paid order, all-or-nothing."""
    mock_charge(card_number)  # the mocked payment step; a decline stops before anything changes
    async with conn.transaction():
        items = await (await conn.execute(
            "SELECT product_id, qty FROM cart_items WHERE user_id=%s ORDER BY product_id", (user_id,)
        )).fetchall()
        if not items:
            raise AppError(422, "empty_cart", "Your cart is empty")
        lines, total, notices = [], 0, []
        for it in items:  # id order => consistent lock order => no deadlocks between checkouts
            p = await (await conn.execute(
                """SELECT id, title, seller_id, listing_type, price, stock, status, start_at, end_at,
                          current_bid, leader_id, bid_count, reserve_price, buy_now_price,
                          clock_timestamp() AS now
                   FROM products WHERE id=%s FOR UPDATE""", (it["product_id"],))).fetchone()
            if not p:
                raise AppError(409, "unavailable", "An item in your cart no longer exists")
            if p["listing_type"] == "fixed":
                cur = await conn.execute(
                    "UPDATE products SET stock = stock - %s WHERE id=%s AND stock >= %s",
                    (it["qty"], p["id"], it["qty"]),
                )
                if cur.rowcount == 0:
                    raise AppError(409, "out_of_stock",
                                   f"'{p['title']}' is out of stock (or fewer than {it['qty']} left)",
                                   product_id=p["id"])
                lines.append((p["id"], it["qty"], p["price"]))
                total += p["price"] * it["qty"]
            else:
                if p["status"] != "active" or p["now"] >= p["end_at"]:
                    raise AppError(409, "auction_closed", f"The auction for '{p['title']}' has ended",
                                   product_id=p["id"])
                if p["now"] < p["start_at"]:
                    raise AppError(409, "auction_not_started",
                                   f"The auction for '{p['title']}' has not started", product_id=p["id"])
                if p["current_bid"] is not None and p["current_bid"] >= p["buy_now_price"]:
                    raise AppError(409, "buy_now_gone",
                                   f"Bidding on '{p['title']}' has passed the Buy-Now price",
                                   product_id=p["id"])
                await conn.execute(
                    "UPDATE products SET status='closed_sold', stock=0, current_bid=%s, leader_id=%s,"
                    " bid_count = bid_count + 1 WHERE id=%s",
                    (p["buy_now_price"], user_id, p["id"]),
                )
                await conn.execute(
                    "INSERT INTO bids (product_id, bidder_id, amount, is_proxy) VALUES (%s,%s,%s,false)",
                    (p["id"], user_id, p["buy_now_price"]),
                )
                await notify(conn, {"product_id": p["id"], "status": "closed_sold",
                                    "current_bid": p["buy_now_price"], "bid_count": p["bid_count"] + 1,
                                    "end_at": p["now"], "bought_now": True})
                await notifications.notify_outcome(
                    conn, product_id=p["id"], title=p["title"], seller_id=p["seller_id"], sold=True,
                    winner_id=user_id, price=p["buy_now_price"])
                lines.append((p["id"], 1, p["buy_now_price"]))
                total += p["buy_now_price"]
                notices.append(p["title"])
        order = await (await conn.execute(
            "INSERT INTO orders (buyer_id, source, status, total, paid_at) "
            "VALUES (%s,'cart','paid',%s, now()) RETURNING id, created_at", (user_id, total)
        )).fetchone()
        for pid, qty, unit in lines:
            await conn.execute(
                "INSERT INTO order_items (order_id, product_id, qty, unit_price) VALUES (%s,%s,%s,%s)",
                (order["id"], pid, qty, unit),
            )
        await conn.execute("DELETE FROM cart_items WHERE user_id=%s", (user_id,))
        u = await (await conn.execute("SELECT email FROM users WHERE id=%s", (user_id,))).fetchone()
        log_email(u["email"], f"Order #{order['id']} confirmed: Rs {total}")
        return {"order_id": order["id"], "total": total, "status": "paid"}


async def list_orders(conn, user_id: int, wins_only: bool = False) -> list[dict]:
    cur = await conn.execute(
        """SELECT o.id, o.source, o.status, o.total, o.created_at, o.paid_at
           FROM orders o WHERE o.buyer_id=%s """ + ("AND o.source='auction_win' " if wins_only else "")
        + "ORDER BY o.created_at DESC, o.id DESC",
        (user_id,),
    )
    orders = await cur.fetchall()
    for o in orders:
        o["items"] = await (await conn.execute(
            """SELECT oi.product_id, p.title, oi.qty, oi.unit_price,
                      (SELECT url FROM product_images i WHERE i.product_id = p.id
                         ORDER BY position LIMIT 1) AS image
               FROM order_items oi JOIN products p ON p.id = oi.product_id WHERE oi.order_id=%s""",
            (o["id"],),
        )).fetchall()
    return orders


async def pay_order(conn, user_id: int, order_id: int, card_number: str) -> dict:
    """'Pay Now' for a won auction (mocked gateway)."""
    mock_charge(card_number)
    async with conn.transaction():
        o = await (await conn.execute(
            "SELECT id, buyer_id, status, total FROM orders WHERE id=%s FOR UPDATE", (order_id,)
        )).fetchone()
        if not o or o["buyer_id"] != user_id:
            raise not_found("Order")
        if o["status"] == "paid":
            raise AppError(409, "already_paid", "This order is already paid")
        await conn.execute("UPDATE orders SET status='paid', paid_at=now() WHERE id=%s", (order_id,))
    return {"order_id": order_id, "status": "paid", "total": o["total"]}
