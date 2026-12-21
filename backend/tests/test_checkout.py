"""Cart, checkout, stock and orders: the app must never oversell."""

import asyncio

import pytest
from conftest import fetch_all, fetch_one, make_auction, make_fixed

from app import db
from app.errors import AppError
from app.services import bidding, checkout
from app.services.closing import close_due_auctions

GOOD_CARD = "4242 4242 4242 4242"


async def add(user, product, qty=1):
    async with db.pool().connection() as conn:
        await checkout.add_to_cart(conn, user, product, qty)


async def pay(user, card=GOOD_CARD):
    async with db.pool().connection() as conn:
        return await checkout.checkout(conn, user, card)


async def try_pay(user, card=GOOD_CARD):
    try:
        return await pay(user, card)
    except AppError as e:
        return e


async def test_checkout_decrements_stock_and_creates_a_paid_order(world):
    pid = await make_fixed(world.seller, price=500, stock=5)
    await add(world.buyers[0], pid, 2)
    res = await pay(world.buyers[0])
    assert res["total"] == 1000 and res["status"] == "paid"
    assert (await fetch_one("SELECT stock FROM products WHERE id=%s", (pid,)))["stock"] == 3
    assert (await fetch_one("SELECT count(*) AS n FROM cart_items"))["n"] == 0
    item = await fetch_one("SELECT qty, unit_price FROM order_items WHERE product_id=%s", (pid,))
    assert item == {"qty": 2, "unit_price": 500}


async def test_ten_buyers_race_for_the_last_item_only_one_gets_it(world):
    pid = await make_fixed(world.seller, price=500, stock=1)
    for b in world.buyers[:10]:
        await add(b, pid)
    results = await asyncio.gather(*(try_pay(b) for b in world.buyers[:10]))
    ok = [r for r in results if isinstance(r, dict)]
    failed = [r for r in results if isinstance(r, AppError)]
    assert len(ok) == 1 and len(failed) == 9
    assert {f.code for f in failed} == {"out_of_stock"}
    assert (await fetch_one("SELECT stock FROM products WHERE id=%s", (pid,)))["stock"] == 0
    assert (await fetch_one("SELECT count(*) AS n FROM order_items WHERE product_id=%s", (pid,)))["n"] == 1


async def test_stock_can_never_go_negative_even_with_raw_sql(world):
    pid = await make_fixed(world.seller, stock=1)
    async with db.pool().connection() as conn:
        with pytest.raises(Exception, match="stock"):
            await conn.execute("UPDATE products SET stock = stock - 2 WHERE id=%s", (pid,))


async def test_checkout_is_all_or_nothing(world):
    a = await make_fixed(world.seller, stock=3, title="Item A")
    b = await make_fixed(world.seller, stock=1, title="Item B")
    await add(world.buyers[0], a, 1)
    await add(world.buyers[0], b, 1)
    await add(world.buyers[1], b, 1)
    await pay(world.buyers[1])  # buyer 1 takes the last B
    res = await try_pay(world.buyers[0])
    assert isinstance(res, AppError) and res.code == "out_of_stock"
    assert (await fetch_one("SELECT stock FROM products WHERE id=%s", (a,)))["stock"] == 3  # untouched
    assert (await fetch_one("SELECT count(*) AS n FROM orders WHERE buyer_id=%s", (world.buyers[0],)))["n"] == 0
    assert (await fetch_one("SELECT count(*) AS n FROM cart_items WHERE user_id=%s", (world.buyers[0],)))["n"] == 2


async def test_declined_card_changes_nothing(world):
    pid = await make_fixed(world.seller, stock=2)
    await add(world.buyers[0], pid)
    res = await try_pay(world.buyers[0], "4000 0000 0000 0002")
    assert isinstance(res, AppError) and res.status == 402
    assert (await fetch_one("SELECT stock FROM products WHERE id=%s", (pid,)))["stock"] == 2
    assert (await fetch_one("SELECT count(*) AS n FROM orders"))["n"] == 0


async def test_cannot_add_out_of_stock_or_auction_only_or_own_items(world):
    sold_out = await make_fixed(world.seller, stock=0)
    auction = await make_auction(world.seller)
    mine = await make_fixed(world.seller, stock=3)
    with pytest.raises(AppError) as e:
        await add(world.buyers[0], sold_out)
    assert e.value.code == "out_of_stock"
    with pytest.raises(AppError) as e:
        await add(world.buyers[0], auction)
    assert e.value.code == "bid_only"
    with pytest.raises(AppError) as e:
        await add(world.seller, mine)
    assert e.value.code == "own_listing"


# ---------------------------------------------------------------- Buy-Now

async def test_buy_now_closes_the_auction_for_everyone_else(world):
    pid = await make_auction(world.seller, starting=1000, buy_now=5000)
    await add(world.buyers[0], pid)
    res = await pay(world.buyers[0])
    assert res["total"] == 5000
    prod = await fetch_one("SELECT status, current_bid, leader_id FROM products WHERE id=%s", (pid,))
    assert prod == {"status": "closed_sold", "current_bid": 5000, "leader_id": world.buyers[0]}
    with pytest.raises(AppError) as e:
        async with db.pool().connection() as conn:
            await bidding.place_bid(conn, pid, world.buyers[1], 6000)
    assert e.value.code == "auction_closed"


async def test_buy_now_racing_a_bid_leaves_one_consistent_outcome(world):
    pid = await make_auction(world.seller, starting=1000, buy_now=5000)
    await add(world.buyers[0], pid)

    async def bid():
        try:
            async with db.pool().connection() as conn:
                return await bidding.place_bid(conn, pid, world.buyers[1], 1000)
        except AppError as e:
            return e

    await asyncio.gather(try_pay(world.buyers[0]), bid())
    prod = await fetch_one("SELECT status, current_bid, leader_id FROM products WHERE id=%s", (pid,))
    assert prod["status"] == "closed_sold" and prod["leader_id"] == world.buyers[0]
    assert prod["current_bid"] == 5000
    assert (await fetch_one("SELECT count(*) AS n FROM order_items WHERE product_id=%s", (pid,)))["n"] == 1


async def test_buy_now_unavailable_after_bids_pass_the_price(world):
    pid = await make_auction(world.seller, starting=1000, increment=100, buy_now=1500)
    async with db.pool().connection() as conn:
        await bidding.place_bid(conn, pid, world.buyers[1], 1500)
    with pytest.raises(AppError) as e:
        await add(world.buyers[0], pid)
    assert e.value.code == "buy_now_gone"


# ---------------------------------------------------------------- winning and paying

async def test_winner_pays_for_a_won_auction(world):
    pid = await make_auction(world.seller)
    async with db.pool().connection() as conn:
        await bidding.place_bid(conn, pid, world.buyers[0], 1000)
        await conn.execute("UPDATE products SET start_at = now() - interval '1 hour', "
                           "end_at = clock_timestamp() - interval '1 second' WHERE id=%s", (pid,))
        await conn.commit()
        await close_due_auctions(conn)
        wins = await checkout.list_orders(conn, world.buyers[0], wins_only=True)
    assert len(wins) == 1 and wins[0]["status"] == "pending_payment"
    oid = wins[0]["id"]
    async with db.pool().connection() as conn:
        with pytest.raises(AppError):  # someone else cannot pay for it
            await checkout.pay_order(conn, world.buyers[1], oid, GOOD_CARD)
        assert (await checkout.pay_order(conn, world.buyers[0], oid, GOOD_CARD))["status"] == "paid"
        with pytest.raises(AppError) as e:
            await checkout.pay_order(conn, world.buyers[0], oid, GOOD_CARD)
    assert e.value.code == "already_paid"
    rows = await fetch_all("SELECT status FROM orders")
    assert [r["status"] for r in rows] == ["paid"]
