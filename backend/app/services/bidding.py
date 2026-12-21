"""The bidding engine: every rule is enforced here, on the server, inside one transaction.

How two bids at the same instant are kept apart
  1. place_bid() takes `SELECT ... FOR UPDATE` on the product row. Concurrent bids on the same
     item queue up behind that lock; each one then sees the committed state left by the
     previous one and is validated against it (current bid + minimum increment).
  2. The end time is compared with the database clock *after* the lock is held, so a bid either
     lands before the auction closes or is rejected after.
  3. Backstop: UNIQUE (product_id, amount) on `bids`. Even if some future code path forgot the
     lock, two equal bids could not both be stored.
"""

import logging
from datetime import UTC, datetime, timedelta

from psycopg.errors import UniqueViolation

from app.config import get_settings
from app.errors import AppError, not_found
from app.security import mask_name
from app.services import notifications
from app.services.closing import close_auction_locked
from app.services.events import log_email, notify

log = logging.getLogger("bidding")
_FAR_FUTURE = datetime.max.replace(tzinfo=UTC)  # a leader with no proxy never ties

_COLS = ("id, title, seller_id, listing_type, starting_price, reserve_price, min_increment, "
         "buy_now_price, start_at, end_at, current_bid, leader_id, bid_count, status")


def min_next_bid(p: dict) -> int:
    if p["current_bid"] is None:
        return p["starting_price"]
    return p["current_bid"] + p["min_increment"]


async def _lock(conn, product_id: int) -> dict:
    cur = await conn.execute(f"SELECT {_COLS} FROM products WHERE id=%s FOR UPDATE", (product_id,))
    p = await cur.fetchone()
    if not p:
        raise not_found("Product")
    return p


async def _db_now(conn):
    return (await (await conn.execute("SELECT clock_timestamp() AS now")).fetchone())["now"]


async def _rejection_if_not_biddable(conn, p: dict, user_id: int, now) -> AppError | None:
    """Returns (not raises) the rejection so that a lazy close performed here still commits."""
    if p["listing_type"] == "fixed":
        raise AppError(422, "not_an_auction", "This item has a fixed price and takes no bids")
    if p["status"] != "active" or now >= p["end_at"]:
        if p["status"] == "active":
            await close_auction_locked(conn, p)
        return AppError(409, "auction_closed", "This auction has ended")
    if now < p["start_at"]:
        return AppError(409, "auction_not_started", "This auction has not started yet")
    if p["seller_id"] == user_id:
        return AppError(403, "own_listing", "You cannot bid on your own listing")
    return None


async def _record_bid(conn, p: dict, state: dict, bidder_id: int, amount: int, is_proxy: bool):
    try:
        cur = await conn.execute(
            "INSERT INTO bids (product_id, bidder_id, amount, is_proxy) VALUES (%s,%s,%s,%s) "
            "RETURNING id, created_at",
            (p["id"], bidder_id, amount, is_proxy),
        )
    except UniqueViolation:  # backstop; unreachable while the row lock is held
        raise AppError(409, "bid_conflict", "Someone just placed that exact bid. Please bid again.") from None
    row = await cur.fetchone()
    state["current_bid"] = amount
    state["leader_id"] = bidder_id
    state["bid_count"] += 1
    state["new_bids"].append(
        {"amount": amount, "bidder_id": bidder_id, "is_proxy": is_proxy, "at": row["created_at"]}
    )


async def _resolve_proxies(conn, p: dict, state: dict) -> None:
    """Proxy bidding: each buyer may store a private maximum; the system bids for them in
    minimum increments. Resolved in closed form (no per-increment loop) from the two highest
    maxima. Equal maxima go to the proxy that was set first."""
    inc = p["min_increment"]
    cur = state["current_bid"]
    leader = state["leader_id"]
    rows = await (await conn.execute(
        "SELECT bidder_id, max_amount, created_at FROM proxy_bids WHERE product_id=%s", (p["id"],)
    )).fetchall()

    leader_max, leader_since = cur, _FAR_FUTURE
    entries = []
    for r in rows:
        if r["bidder_id"] == leader:
            leader_max, leader_since = max(cur, r["max_amount"]), r["created_at"]
        elif r["max_amount"] >= cur + inc:  # can legally outbid the displayed bid
            entries.append((-r["max_amount"], r["created_at"], r["bidder_id"], r["max_amount"]))
    if not entries:
        return
    entries.append((-leader_max, leader_since, leader, leader_max))
    entries.sort(key=lambda e: (e[0], e[1]))  # highest max first; equal max -> earlier proxy first
    winner, second = entries[0], entries[1]
    w_id, w_max = winner[2], winner[3]
    s_id, s_max = second[2], second[3]

    if cur + inc <= s_max < w_max:  # the runner-up bids up to its own maximum first
        await _record_bid(conn, p, state, s_id, s_max, True)
        cur = s_max
    price = w_max if s_max >= w_max else min(w_max, cur + inc)
    await _record_bid(conn, p, state, w_id, price, True)


async def _finish(conn, p: dict, state: dict, now, previous_leader: int | None) -> dict:
    """Apply anti-sniping, persist the new state, tell listeners, email the outbid bidder."""
    s = get_settings()
    end_at = p["end_at"]
    extended = False
    if end_at - now <= timedelta(seconds=s.anti_snipe_window_seconds):
        end_at = end_at + timedelta(seconds=s.anti_snipe_extension_seconds)
        extended = True
    await conn.execute(
        "UPDATE products SET current_bid=%s, leader_id=%s, bid_count=%s, end_at=%s WHERE id=%s",
        (state["current_bid"], state["leader_id"], state["bid_count"], end_at, p["id"]),
    )
    ids = {b["bidder_id"] for b in state["new_bids"]}
    names = {
        r["id"]: r for r in await (await conn.execute(
            "SELECT id, name, email FROM users WHERE id = ANY(%s)", (list(ids | {previous_leader} - {None}),)
        )).fetchall()
    }
    await notify(conn, {
        "product_id": p["id"], "status": "active", "current_bid": state["current_bid"],
        "bid_count": state["bid_count"], "end_at": end_at, "extended": extended,
        "new_bids": [
            {"amount": b["amount"], "bidder": mask_name(names[b["bidder_id"]]["name"]),
             "is_proxy": b["is_proxy"], "at": b["at"]}
            for b in state["new_bids"]
        ],
    })
    if previous_leader and previous_leader != state["leader_id"] and previous_leader in names:
        log_email(names[previous_leader]["email"],
                  f"You were outbid on '{p['title']}': now Rs {state['current_bid']}.")
        await notifications.add(conn, previous_leader, "outbid", p["id"],
                                f"You were outbid on '{p['title']}'. The bid is now Rs {state['current_bid']}.")
    p["end_at"], p["current_bid"] = end_at, state["current_bid"]
    return {
        "current_bid": state["current_bid"],
        "min_next_bid": state["current_bid"] + p["min_increment"],
        "bid_count": state["bid_count"],
        "end_at": end_at,
        "extended": extended,
    }


def _new_state(p: dict) -> dict:
    return {"current_bid": p["current_bid"], "leader_id": p["leader_id"],
            "bid_count": p["bid_count"], "new_bids": []}


async def place_bid(conn, product_id: int, user_id: int, amount: int) -> dict:
    """Place a manual bid. Raises AppError with a clear message if the rules reject it."""
    async with conn.transaction():
        p = await _lock(conn, product_id)
        now = await _db_now(conn)
        rejection = await _rejection_if_not_biddable(conn, p, user_id, now)
        if rejection is None:
            if p["leader_id"] == user_id:
                rejection = AppError(422, "already_leading", "You already hold the highest bid")
            elif amount < min_next_bid(p):
                need = min_next_bid(p)
                rejection = AppError(
                    422, "bid_too_low",
                    f"Your bid must be at least Rs {need} "
                    + ("(the starting price)" if p["current_bid"] is None
                       else f"(current bid Rs {p['current_bid']} + minimum increment Rs {p['min_increment']})"),
                    min_bid=need, current_bid=p["current_bid"],
                )
        if rejection is None:
            state, prev = _new_state(p), p["leader_id"]
            await _record_bid(conn, p, state, user_id, amount, False)
            await _resolve_proxies(conn, p, state)
            result = await _finish(conn, p, state, now, prev)
            result.update(accepted=True, leading=state["leader_id"] == user_id,
                          your_bid=amount, auto_outbid=state["leader_id"] != user_id)
            return result
    raise rejection  # raised after the block so a lazy close above is committed, not rolled back


async def set_proxy_bid(conn, product_id: int, user_id: int, max_amount: int) -> dict:
    """Store the buyer's maximum. If they are not leading, bid the minimum now; the engine then
    raises their bid automatically whenever someone outbids them, up to the maximum."""
    async with conn.transaction():
        p = await _lock(conn, product_id)
        now = await _db_now(conn)
        rejection = await _rejection_if_not_biddable(conn, p, user_id, now)
        need = min_next_bid(p)
        if rejection is None:
            leading = p["leader_id"] == user_id
            floor = p["current_bid"] + 1 if leading else need
            if max_amount < floor:
                rejection = AppError(
                    422, "bid_too_low",
                    f"Your maximum must be at least Rs {floor}", min_bid=floor,
                    current_bid=p["current_bid"],
                )
        if rejection is None:
            state, prev = _new_state(p), p["leader_id"]
            await conn.execute(
                """INSERT INTO proxy_bids (product_id, bidder_id, max_amount) VALUES (%s,%s,%s)
                   ON CONFLICT (product_id, bidder_id)
                   DO UPDATE SET max_amount = EXCLUDED.max_amount""",
                (p["id"], user_id, max_amount),
            )
            if not leading:
                await _record_bid(conn, p, state, user_id, need, True)
            await _resolve_proxies(conn, p, state)
            if not state["new_bids"]:  # only the private maximum changed: nothing public happened
                return {"accepted": True, "leading": True, "max_amount": max_amount,
                        "current_bid": p["current_bid"], "min_next_bid": min_next_bid(p),
                        "bid_count": p["bid_count"], "end_at": p["end_at"], "extended": False}
            result = await _finish(conn, p, state, now, prev)
            result.update(accepted=True, leading=state["leader_id"] == user_id, max_amount=max_amount)
            return result
    raise rejection
