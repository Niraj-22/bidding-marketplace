"""Notifications, watchlist, profile and seller info."""

import pytest
from conftest import fetch_all, fetch_one, make_auction
from httpx import ASGITransport, AsyncClient

from app import db
from app.errors import AppError
from app.main import app
from app.security import hash_password
from app.services import bidding, notifications, watchlist
from app.services.closing import close_due_auctions


async def bid(user, pid, amount):
    async with db.pool().connection() as conn:
        return await bidding.place_bid(conn, pid, user, amount)


async def _expire(pid):
    async with db.pool().connection() as conn:
        await conn.execute("UPDATE products SET start_at = now() - interval '1 hour', "
                           "end_at = clock_timestamp() - interval '1 second' WHERE id=%s", (pid,))
        await conn.commit()


async def test_being_outbid_creates_a_notification_for_the_previous_leader(world):
    a, b = world.buyers[0], world.buyers[1]
    pid = await make_auction(world.seller, title="Brass lamp")
    await bid(a, pid, 1000)
    assert await fetch_all("SELECT 1 FROM notifications WHERE user_id=%s", (a,)) == []
    await bid(b, pid, 1050)
    rows = await fetch_all("SELECT kind, message, read_at FROM notifications WHERE user_id=%s", (a,))
    assert [r["kind"] for r in rows] == ["outbid"] and "1050" in rows[0]["message"] and rows[0]["read_at"] is None
    assert await fetch_all("SELECT 1 FROM notifications WHERE user_id=%s", (b,)) == []  # the leader is not told


async def test_a_rejected_bid_notifies_nobody(world):
    a, b = world.buyers[0], world.buyers[1]
    pid = await make_auction(world.seller)
    await bid(a, pid, 1000)
    with pytest.raises(AppError):
        await bid(b, pid, 1001)  # too low: rolled back
    assert (await fetch_one("SELECT count(*) AS n FROM notifications"))["n"] == 0


async def test_closing_tells_winner_losers_and_seller(world):
    a, b, c = world.buyers[:3]
    pid = await make_auction(world.seller, title="Old clock")
    await bid(a, pid, 1000)
    await bid(b, pid, 1050)
    await bid(c, pid, 1100)
    await _expire(pid)
    async with db.pool().connection() as conn:
        await close_due_auctions(conn)
    kinds = {}
    for r in await fetch_all("SELECT user_id, kind FROM notifications WHERE kind <> 'outbid'"):
        kinds.setdefault(r["user_id"], []).append(r["kind"])
    assert kinds[c] == ["won"] and kinds[a] == ["lost"] and kinds[b] == ["lost"]
    assert kinds[world.seller] == ["listing_sold"]


async def test_unsold_auction_notifies_seller_and_bidders(world):
    a = world.buyers[0]
    pid = await make_auction(world.seller, reserve=5000)
    await bid(a, pid, 1000)
    await _expire(pid)
    async with db.pool().connection() as conn:
        await close_due_auctions(conn)
    kinds = {r["user_id"]: r["kind"] for r in await fetch_all("SELECT user_id, kind FROM notifications WHERE kind <> 'outbid'")}
    assert kinds == {a: "lost", world.seller: "listing_unsold"}


async def test_read_and_unread_counts(world):
    a = world.buyers[0]
    async with db.pool().connection() as conn:
        await notifications.add(conn, a, "outbid", None, "one")
        await notifications.add(conn, a, "outbid", None, "two")
        assert (await notifications.list_for(conn, a))["unread"] == 2
        first = (await notifications.list_for(conn, a))["items"][0]["id"]
        await notifications.mark_read(conn, a, [first])
        assert await notifications.unread_count(conn, a) == 1
        await notifications.mark_read(conn, a, None)
        assert await notifications.unread_count(conn, a) == 0


async def test_watchlist_add_remove_and_cannot_watch_own_listing(world):
    a = world.buyers[0]
    pid = await make_auction(world.seller)
    async with db.pool().connection() as conn:
        await watchlist.add(conn, a, pid)
        await watchlist.add(conn, a, pid)  # idempotent
        assert [c["id"] for c in await watchlist.list_cards(conn, a)] == [pid]
        await watchlist.remove(conn, a, pid)
        assert await watchlist.list_cards(conn, a) == []
        with pytest.raises(AppError) as e:
            await watchlist.add(conn, world.seller, pid)
    assert e.value.code == "own_listing"


@pytest.fixture
async def client(world):
    async with db.pool().connection() as conn:  # real password so we can log in over HTTP
        await conn.execute("UPDATE users SET password_hash=%s WHERE id=%s", (hash_password("oldpassword1"), world.buyers[0]))
        await conn.commit()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_profile_name_and_password_change_over_http(client, world):
    r = await client.post("/api/auth/login", json={"email": "buyer0@test.dev", "password": "oldpassword1"})
    assert r.status_code == 200
    assert (await client.patch("/api/auth/me", json={"name": "Renamed Buyer"})).json()["name"] == "Renamed Buyer"
    bad = await client.post("/api/auth/password", json={"current_password": "nope", "new_password": "newpassword1"})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "wrong_password"
    assert (await client.post("/api/auth/password", json={"current_password": "oldpassword1", "new_password": "newpassword1"})).status_code == 204
    await client.post("/api/auth/logout")
    assert (await client.post("/api/auth/login", json={"email": "buyer0@test.dev", "password": "oldpassword1"})).status_code == 401
    assert (await client.post("/api/auth/login", json={"email": "buyer0@test.dev", "password": "newpassword1"})).status_code == 200


async def test_product_page_shows_seller_and_watch_state(client, world):
    pid = await make_auction(world.seller)
    await client.post("/api/auth/login", json={"email": "buyer0@test.dev", "password": "oldpassword1"})
    page = (await client.get(f"/api/products/{pid}")).json()
    assert page["seller"]["name"] == "Seller" and page["seller"]["live_listings"] >= 1 and page["watching"] is False
    assert (await client.put(f"/api/watchlist/{pid}")).status_code == 204
    assert (await client.get(f"/api/products/{pid}")).json()["watching"] is True
    assert [c["id"] for c in (await client.get("/api/watchlist")).json()] == [pid]
    assert (await client.get("/api/notifications")).json() == {"items": [], "unread": 0}
