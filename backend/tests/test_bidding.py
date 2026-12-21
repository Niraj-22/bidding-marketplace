"""Bidding rules: increment, closed auction, concurrent bids, anti-sniping (+ reserve, proxy)."""

import asyncio
import random

import pytest
from conftest import fetch_all, fetch_one, make_auction
from psycopg.errors import UniqueViolation

from app import db
from app.errors import AppError
from app.services import bidding
from app.services.closing import close_due_auctions


async def bid(user: int, product: int, amount: int):
    async with db.pool().connection() as conn:
        return await bidding.place_bid(conn, product, user, amount)


async def try_bid(user: int, product: int, amount: int):
    """Returns the result dict or the AppError, so concurrent runs can be tallied."""
    try:
        return await bid(user, product, amount)
    except AppError as e:
        return e


# ---------------------------------------------------------------- increment rule

async def test_first_bid_must_reach_starting_price(world):
    pid = await make_auction(world.seller, starting=1000)
    with pytest.raises(AppError) as e:
        await bid(world.buyers[0], pid, 999)
    assert e.value.status == 422 and e.value.code == "bid_too_low"
    assert "1000" in e.value.message  # the message says what the minimum is
    assert (await bid(world.buyers[0], pid, 1000))["current_bid"] == 1000


async def test_bid_must_beat_current_by_the_increment(world):
    pid = await make_auction(world.seller, starting=1000, increment=50)
    await bid(world.buyers[0], pid, 1000)
    with pytest.raises(AppError) as e:
        await bid(world.buyers[1], pid, 1049)  # one rupee short
    assert e.value.code == "bid_too_low" and e.value.extra["min_bid"] == 1050
    assert "1050" in e.value.message
    res = await bid(world.buyers[1], pid, 1050)  # exactly current + increment is fine
    assert res["leading"] and res["current_bid"] == 1050 and res["min_next_bid"] == 1100


async def test_rejected_bids_leave_no_trace(world):
    pid = await make_auction(world.seller)
    await bid(world.buyers[0], pid, 1000)
    await try_bid(world.buyers[1], pid, 1001)
    rows = await fetch_all("SELECT amount FROM bids WHERE product_id=%s", (pid,))
    assert [r["amount"] for r in rows] == [1000]


async def test_leader_cannot_outbid_themselves_and_seller_cannot_bid(world):
    pid = await make_auction(world.seller)
    await bid(world.buyers[0], pid, 1000)
    with pytest.raises(AppError) as e:
        await bid(world.buyers[0], pid, 2000)
    assert e.value.code == "already_leading"
    with pytest.raises(AppError) as e:
        await bid(world.seller, pid, 5000)
    assert e.value.code == "own_listing"


# ---------------------------------------------------------------- closed auction

async def test_closed_auction_rejects_bids_and_closes_lazily(world):
    pid = await make_auction(world.seller, start_in=-600, end_in=-1)  # already past its end
    with pytest.raises(AppError) as e:
        await bid(world.buyers[0], pid, 1000)
    assert e.value.status == 409 and e.value.code == "auction_closed"
    row = await fetch_one("SELECT status, bid_count FROM products WHERE id=%s", (pid,))
    assert row["status"] == "closed_unsold" and row["bid_count"] == 0  # and it got closed


async def test_bid_on_an_auction_already_marked_closed_is_rejected(world):
    pid = await make_auction(world.seller)
    await bid(world.buyers[0], pid, 1000)
    async with db.pool().connection() as conn:
        await conn.execute("UPDATE products SET status='closed_sold' WHERE id=%s", (pid,))
        await conn.commit()
    with pytest.raises(AppError) as e:
        await bid(world.buyers[1], pid, 5000)
    assert e.value.code == "auction_closed"


async def test_auction_not_started_rejects(world):
    pid = await make_auction(world.seller, start_in=600, end_in=3600)
    with pytest.raises(AppError) as e:
        await bid(world.buyers[0], pid, 1000)
    assert e.value.code == "auction_not_started"


async def test_bid_racing_the_close_is_either_before_or_rejected(world):
    """A bid sent while the auction expires must not slip in after the close."""
    pid = await make_auction(world.seller, start_in=-600, end_in=3600)
    await bid(world.buyers[0], pid, 1000)
    async with db.pool().connection() as conn:  # end 1s from now, bypassing anti-sniping
        await conn.execute("UPDATE products SET end_at = clock_timestamp() + interval '1 second' "
                           "WHERE id=%s", (pid,))
        await conn.commit()
    await asyncio.sleep(1.3)
    results = await asyncio.gather(
        close_due_auctions_in_conn(), try_bid(world.buyers[1], pid, 1050)
    )
    assert isinstance(results[1], AppError) and results[1].code == "auction_closed"
    row = await fetch_one("SELECT status, current_bid FROM products WHERE id=%s", (pid,))
    assert row["status"] == "closed_sold" and row["current_bid"] == 1000


async def close_due_auctions_in_conn():
    async with db.pool().connection() as conn:
        return await close_due_auctions(conn)


# ---------------------------------------------------------------- concurrency

async def test_twenty_identical_bids_at_once_accept_exactly_one(world):
    pid = await make_auction(world.seller, starting=1000)
    results = await asyncio.gather(*(try_bid(b, pid, 1000) for b in world.buyers[:20]))
    accepted = [r for r in results if isinstance(r, dict)]
    rejected = [r for r in results if isinstance(r, AppError)]
    assert len(accepted) == 1 and len(rejected) == 19
    assert {r.code for r in rejected} <= {"bid_too_low", "already_leading", "bid_conflict"}
    rows = await fetch_all("SELECT amount FROM bids WHERE product_id=%s", (pid,))
    assert len(rows) == 1 and rows[0]["amount"] == 1000


async def test_concurrent_mixed_bids_stay_consistent(world):
    """20 buyers bid different amounts at once, in random order. Whatever the interleaving, every
    stored bid must beat the previous one by the increment and the stored state must match."""
    pid = await make_auction(world.seller, starting=1000, increment=50)
    amounts = [1000 + 50 * i for i in range(20)]
    random.shuffle(amounts)
    await asyncio.gather(*(try_bid(b, pid, a) for b, a in zip(world.buyers[:20], amounts)))
    rows = await fetch_all("SELECT amount, bidder_id FROM bids WHERE product_id=%s ORDER BY id", (pid,))
    seq = [r["amount"] for r in rows]
    assert seq and all(b - a >= 50 for a, b in zip(seq, seq[1:])), seq
    prod = await fetch_one("SELECT current_bid, leader_id, bid_count FROM products WHERE id=%s", (pid,))
    assert prod["current_bid"] == seq[-1] == max(seq)
    assert prod["leader_id"] == rows[-1]["bidder_id"] and prod["bid_count"] == len(rows)


async def test_unique_constraint_is_a_backstop_even_without_the_lock(world):
    pid = await make_auction(world.seller)
    async with db.pool().connection() as conn:
        await conn.execute("INSERT INTO bids (product_id, bidder_id, amount) VALUES (%s,%s,1000)",
                           (pid, world.buyers[0]))
        with pytest.raises(UniqueViolation):
            await conn.execute("INSERT INTO bids (product_id, bidder_id, amount) VALUES (%s,%s,1000)",
                               (pid, world.buyers[1]))


# ---------------------------------------------------------------- anti-sniping

async def test_bid_in_last_two_minutes_extends_end_by_two_minutes(world):
    pid = await make_auction(world.seller, end_in=90)
    before = (await fetch_one("SELECT end_at FROM products WHERE id=%s", (pid,)))["end_at"]
    res = await bid(world.buyers[0], pid, 1000)
    after = (await fetch_one("SELECT end_at FROM products WHERE id=%s", (pid,)))["end_at"]
    assert res["extended"] and (after - before).total_seconds() == 120


async def test_bid_before_the_last_two_minutes_does_not_extend(world):
    pid = await make_auction(world.seller, end_in=600)
    before = (await fetch_one("SELECT end_at FROM products WHERE id=%s", (pid,)))["end_at"]
    res = await bid(world.buyers[0], pid, 1000)
    after = (await fetch_one("SELECT end_at FROM products WHERE id=%s", (pid,)))["end_at"]
    assert not res["extended"] and after == before


async def test_repeated_sniping_keeps_extending(world):
    pid = await make_auction(world.seller, end_in=60)
    await bid(world.buyers[0], pid, 1000)      # 60s left -> +120s  (now ~180s left)
    async with db.pool().connection() as conn:  # fast-forward: pull the end to 30s away
        await conn.execute("UPDATE products SET end_at = clock_timestamp() + interval '30 seconds' "
                           "WHERE id=%s", (pid,))
        await conn.commit()
    res = await bid(world.buyers[1], pid, 1050)
    left = await fetch_one(
        "SELECT extract(epoch FROM end_at - clock_timestamp()) AS s FROM products WHERE id=%s", (pid,))
    assert res["extended"] and 140 < left["s"] <= 150   # 30s left + 120s extension


# ---------------------------------------------------------------- closing and reserve

async def _expire(pid: int):
    async with db.pool().connection() as conn:
        await conn.execute("UPDATE products SET start_at = now() - interval '1 hour', "
                           "end_at = clock_timestamp() - interval '1 second' WHERE id=%s", (pid,))
        await conn.commit()


async def test_reserve_met_winner_gets_a_pending_order(world):
    pid = await make_auction(world.seller, reserve=1200)
    await bid(world.buyers[0], pid, 1000)
    await bid(world.buyers[1], pid, 1250)
    await _expire(pid)
    async with db.pool().connection() as conn:
        assert await close_due_auctions(conn) == 1
    prod = await fetch_one("SELECT status FROM products WHERE id=%s", (pid,))
    order = await fetch_one("SELECT buyer_id, total, status, source FROM orders WHERE auction_product_id=%s", (pid,))
    assert prod["status"] == "closed_sold"
    assert order == {"buyer_id": world.buyers[1], "total": 1250, "status": "pending_payment",
                     "source": "auction_win"}


async def test_reserve_not_met_means_no_sale(world):
    pid = await make_auction(world.seller, reserve=5000)
    await bid(world.buyers[0], pid, 1000)
    await _expire(pid)
    async with db.pool().connection() as conn:
        await close_due_auctions(conn)
    assert (await fetch_one("SELECT status FROM products WHERE id=%s", (pid,)))["status"] == "closed_unsold"
    assert await fetch_one("SELECT 1 FROM orders") is None


async def test_closing_twice_creates_one_order(world):
    pid = await make_auction(world.seller)
    await bid(world.buyers[0], pid, 1000)
    await _expire(pid)
    await asyncio.gather(*(close_due_auctions_in_conn() for _ in range(5)))
    assert (await fetch_one("SELECT count(*) AS n FROM orders"))["n"] == 1


# ---------------------------------------------------------------- proxy bidding (bonus)

async def proxy(user, product, maximum):
    async with db.pool().connection() as conn:
        return await bidding.set_proxy_bid(conn, product, user, maximum)


async def state(pid):
    return await fetch_one("SELECT current_bid, leader_id FROM products WHERE id=%s", (pid,))


async def test_proxy_bids_automatically_against_manual_bids(world):
    a, b = world.buyers[0], world.buyers[1]
    pid = await make_auction(world.seller, starting=1000, increment=50)
    await bid(a, pid, 1000)
    res = await proxy(b, pid, 2000)            # B starts at the minimum and holds a hidden max
    assert res["leading"] and (await state(pid)) == {"current_bid": 1050, "leader_id": b}
    await bid(a, pid, 1500)                    # a manual bid, below B's maximum...
    assert (await state(pid)) == {"current_bid": 1550, "leader_id": b}   # ...B answers by one step
    await bid(a, pid, 1950)
    assert (await state(pid)) == {"current_bid": 2000, "leader_id": b}   # capped at B's maximum
    res = await bid(a, pid, 2050)              # now A really does beat B's maximum
    assert res["leading"] and (await state(pid))["leader_id"] == a


async def test_two_proxies_resolve_to_second_highest_plus_increment(world):
    a, b = world.buyers[0], world.buyers[1]
    pid = await make_auction(world.seller, starting=1000, increment=100)
    await proxy(a, pid, 3000)
    await proxy(b, pid, 2000)
    assert (await state(pid)) == {"current_bid": 2100, "leader_id": a}
    rows = await fetch_all("SELECT amount FROM bids WHERE product_id=%s ORDER BY amount", (pid,))
    assert [r["amount"] for r in rows] == [1000, 1100, 2000, 2100]  # B opens at the minimum


async def test_proxy_ties_go_to_the_earlier_bidder(world):
    a, b = world.buyers[0], world.buyers[1]
    pid = await make_auction(world.seller, starting=1000, increment=100)
    await proxy(a, pid, 2000)
    await proxy(b, pid, 2000)
    assert (await state(pid)) == {"current_bid": 2000, "leader_id": a}


async def test_proxy_raise_by_leader_does_not_create_a_public_bid(world):
    a = world.buyers[0]
    pid = await make_auction(world.seller)
    await proxy(a, pid, 2000)
    before = (await fetch_one("SELECT bid_count FROM products WHERE id=%s", (pid,)))["bid_count"]
    await proxy(a, pid, 3000)
    assert (await fetch_one("SELECT bid_count FROM products WHERE id=%s", (pid,)))["bid_count"] == before
