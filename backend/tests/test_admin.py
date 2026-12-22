"""Seller/admin listing rules, and the HTTP layer end to end (cookie auth, error shape, roles)."""

from datetime import UTC, datetime, timedelta

import pytest
from conftest import fetch_one, make_auction
from httpx import ASGITransport, AsyncClient

from app import db
from app.errors import AppError
from app.main import app
from app.schemas import ProductIn
from app.services import admin, bidding


def auction(**kw) -> ProductIn:
    now = datetime.now(UTC)
    base = dict(title="Brass lamp", description="A lamp", category_id=1, listing_type="auction",
                starting_price=1000, min_increment=100, start_at=now - timedelta(minutes=1),
                end_at=now + timedelta(hours=1))
    return ProductIn(**{**base, **kw})


async def test_create_fixed_and_auction_listings(world):
    async with db.pool().connection() as conn:
        fixed = await admin.create_product(conn, world.seller, ProductIn(
            title="Desk lamp", category_id=1, listing_type="fixed", price=900, stock=4))
        auc = await admin.create_product(conn, world.seller, auction(reserve_price=3000))
    row = await fetch_one("SELECT listing_type, price, stock, reserve_price FROM products WHERE id=%s", (auc,))
    assert row["listing_type"] == "auction" and row["price"] is None and row["reserve_price"] == 3000
    assert (await fetch_one("SELECT price, stock FROM products WHERE id=%s", (fixed,))) == {"price": 900, "stock": 4}
    # a placeholder picture is added when no image is given
    assert (await fetch_one("SELECT count(*) AS n FROM product_images WHERE product_id=%s", (auc,)))["n"] == 1


@pytest.mark.parametrize("kw, fragment", [
    (dict(start_at=datetime.now(UTC) - timedelta(hours=2), end_at=datetime.now(UTC) - timedelta(minutes=5)), "future"),
    (dict(reserve_price=500), "reserve"),
    (dict(listing_type="auction_buy_now"), "Buy-Now"),
    (dict(listing_type="auction_buy_now", buy_now_price=900), "above the starting price"),
    (dict(min_increment=None), "min_increment"),
])
async def test_invalid_auctions_are_rejected_with_a_clear_message(world, kw, fragment):
    async with db.pool().connection() as conn:
        with pytest.raises(AppError) as e:
            await admin.create_product(conn, world.seller, auction(**kw))
    assert e.value.status == 422 and fragment in e.value.message


async def test_database_check_constraints_back_up_the_service_rules(world):
    pid = await make_auction(world.seller)
    async with db.pool().connection() as conn:
        with pytest.raises(Exception, match="products_"):  # a fixed item cannot carry auction fields
            await conn.execute("UPDATE products SET listing_type='fixed', price=10 WHERE id=%s", (pid,))


async def test_pricing_is_locked_once_bids_exist_but_description_can_change(world):
    pid = await make_auction(world.seller, starting=1000)
    async with db.pool().connection() as conn:
        await bidding.place_bid(conn, pid, world.buyers[0], 1000)
        with pytest.raises(AppError) as e:
            await admin.update_product(conn, {"id": world.seller}, pid, auction(starting_price=500))
        assert e.value.code == "bids_exist"
        await admin.update_product(conn, {"id": world.seller}, pid, auction(
            title="Renamed lamp", description="New text", starting_price=1000, min_increment=50,
            start_at=(await fetch_one("SELECT start_at FROM products WHERE id=%s", (pid,)))["start_at"]))
    assert (await fetch_one("SELECT title FROM products WHERE id=%s", (pid,)))["title"] == "Renamed lamp"


async def test_only_the_owner_can_edit(world):
    pid = await make_auction(world.seller)
    async with db.pool().connection() as conn:
        with pytest.raises(AppError) as e:
            await admin.update_product(conn, {"id": world.buyers[0]}, pid, auction())
    assert e.value.status == 403


# ---------------------------------------------------------------- HTTP layer

@pytest.fixture
async def client(world):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def _signup(client, email="new@test.dev"):
    r = await client.post("/api/auth/signup", json={"email": email, "name": "Newbie", "password": "longenough1"})
    assert r.status_code == 201 and r.json()["role"] == "buyer"  # signup can never create an admin


async def test_signup_login_bid_over_http_with_consistent_errors(client, world):
    pid = await make_auction(world.seller, starting=1000, increment=50)
    assert (await client.post(f"/api/products/{pid}/bids", json={"amount": 1000})).status_code == 401
    await _signup(client)
    assert (await client.post("/api/auth/signup", json={"email": "NEW@test.dev", "name": "Dup", "password": "longenough1"})
            ).json()["error"]["code"] == "email_taken"
    low = await client.post(f"/api/products/{pid}/bids", json={"amount": 1})
    assert low.status_code == 422 and low.json()["error"]["code"] == "bid_too_low"
    ok = await client.post(f"/api/products/{pid}/bids", json={"amount": 1000})
    assert ok.status_code == 200 and ok.json()["leading"] is True
    again = await client.post(f"/api/products/{pid}/bids", json={"amount": 5000})
    assert again.json()["error"]["code"] == "already_leading"
    page = (await client.get(f"/api/products/{pid}")).json()
    assert page["current_bid"] == 1000 and page["is_leading"] is True and page["min_next_bid"] == 1050
    hist = (await client.get(f"/api/products/{pid}/bids")).json()
    assert hist[0]["bidder"] == "N***e"  # masked


async def test_buyers_cannot_use_admin_endpoints_and_bad_credentials_are_refused(client, world):
    await _signup(client, "buyer-x@test.dev")
    assert (await client.get("/api/admin/products")).status_code == 403
    await client.post("/api/auth/logout")
    bad = await client.post("/api/auth/login", json={"email": "buyer-x@test.dev", "password": "wrong-password"})
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "bad_credentials"


async def test_catalogue_search_filter_and_sort_over_http(client, world):
    cheap = await make_auction(world.seller, title="Cheap lamp", starting=100)
    dear = await make_auction(world.seller, title="Dear lamp", starting=9000)
    async with db.pool().connection() as conn:
        await conn.execute("UPDATE products SET end_at = end_at - interval '30 minutes' WHERE id=%s", (dear,))
        await conn.commit()
    by_price = (await client.get("/api/products", params={"sort": "price_desc"})).json()
    assert [i["id"] for i in by_price["items"]] == [dear, cheap]
    soonest = (await client.get("/api/products", params={"sort": "ending_soon"})).json()
    assert soonest["items"][0]["id"] == dear
    assert (await client.get("/api/products", params={"q": "dear"})).json()["total"] == 1
    assert (await client.get("/api/products", params={"category": 2})).json()["total"] == 0
    assert (await client.get("/api/products", params={"max_price": 500})).json()["items"][0]["id"] == cheap


# ---------------------------------------------------------------- demo reset

async def test_reseed_works_through_the_real_route_without_waiting_on_its_own_connection(
        client, world, monkeypatch):
    """The route's admin check reads `users` on the request's connection. The reset must not wait on
    that lock (it did, and timed out on the live site), so run it through HTTP as a real admin."""
    import time

    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "allow_reseed", True)
    await _signup(client, "boss@test.dev")
    async with db.pool().connection() as conn:
        await conn.execute("UPDATE users SET role='admin' WHERE email='boss@test.dev'")
        await conn.commit()
    started = time.perf_counter()
    r = await client.post("/api/admin/reseed")
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert time.perf_counter() - started < 15  # a self-deadlock would sit until the 20 s lock timeout
    assert (await fetch_one("SELECT count(*) AS n FROM products"))["n"] == 44


async def test_reseed_is_off_by_default_and_wipes_and_reseeds_when_enabled(world, monkeypatch):
    from app.config import get_settings
    from app.routers import admin as admin_router

    monkeypatch.setattr(get_settings(), "allow_reseed", False)
    with pytest.raises(AppError) as e:
        await admin_router.reseed(None, None)
    assert e.value.status == 403 and e.value.code == "reseed_disabled"

    monkeypatch.setattr(get_settings(), "allow_reseed", True)
    await make_auction(world.seller, title="Will be wiped")
    await admin_router.reseed(None, None)
    assert (await fetch_one("SELECT count(*) AS n FROM products WHERE title='Will be wiped'"))["n"] == 0
    assert (await fetch_one("SELECT count(*) AS n FROM products"))["n"] == 44
    assert (await fetch_one("SELECT count(*) AS n FROM users WHERE role='admin'"))["n"] == 1
