"""Tests run against a REAL Postgres (the compose `db` service), never mocks: the bidding rules
depend on row locks and constraints, which only a real database can prove.

Run:  docker compose up -d db   then   uv run pytest        (or `docker compose run --rm api pytest`)
"""

import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
import pytest_asyncio

if sys.platform == "win32":  # psycopg's async mode needs the selector loop on Windows
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

ADMIN_URL = os.environ.get(
    "TEST_ADMIN_DATABASE_URL", "postgresql://marketplace:marketplace@localhost:5433/postgres"
)
TEST_DB = "marketplace_test"
os.environ["DATABASE_URL"] = ADMIN_URL.rsplit("/", 1)[0] + "/" + TEST_DB
os.environ["EMBED_PROVIDER"] = "none"
os.environ["LLM_PROVIDER"] = "none"

from app import db  # noqa: E402  (must come after the env is set)


@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def database():
    async with await psycopg.AsyncConnection.connect(ADMIN_URL, autocommit=True) as c:
        await c.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        await c.execute(f"CREATE DATABASE {TEST_DB}")
    await db.open_pool(min_size=2, max_size=40)
    await db.apply_schema()
    yield
    await db.close_pool()


@pytest_asyncio.fixture(loop_scope="session")
async def world(database):
    """Fresh data for each test: 1 admin/seller, 25 buyers, 2 categories."""
    async with db.pool().connection() as conn:
        await conn.execute(
            "TRUNCATE users, categories, products, bids, orders, order_items, cart_items, proxy_bids "
            "RESTART IDENTITY CASCADE"
        )
        await conn.execute("INSERT INTO categories (name) VALUES ('Electronics'), ('Furniture')")
        seller = (await (await conn.execute(
            "INSERT INTO users (email, name, password_hash, role) "
            "VALUES ('seller@test.dev','Seller','x','admin') RETURNING id")).fetchone())["id"]
        buyers = []
        for i in range(25):
            r = await (await conn.execute(
                "INSERT INTO users (email, name, password_hash) VALUES (%s,%s,'x') RETURNING id",
                (f"buyer{i}@test.dev", f"Buyer{i}"))).fetchone()
            buyers.append(r["id"])
        await conn.commit()
    return type("World", (), {"seller": seller, "buyers": buyers})


async def make_auction(seller: int, *, start_in=-60, end_in=3600, starting=1000, increment=50,
                       reserve=None, buy_now=None, title="Test auction") -> int:
    now = datetime.now(UTC)
    async with db.pool().connection() as conn:
        row = await (await conn.execute(
            """INSERT INTO products (seller_id, category_id, title, listing_type, starting_price,
                   min_increment, reserve_price, buy_now_price, start_at, end_at, stock)
               VALUES (%s, 1, %s, %s, %s, %s, %s, %s, %s, %s, 1) RETURNING id""",
            (seller, title, "auction_buy_now" if buy_now else "auction", starting, increment,
             reserve, buy_now, now + timedelta(seconds=start_in), now + timedelta(seconds=end_in)),
        )).fetchone()
        await conn.commit()
    return row["id"]


async def make_fixed(seller: int, *, price=500, stock=1, title="Test item") -> int:
    async with db.pool().connection() as conn:
        row = await (await conn.execute(
            "INSERT INTO products (seller_id, category_id, title, listing_type, price, stock) "
            "VALUES (%s, 1, %s, 'fixed', %s, %s) RETURNING id", (seller, title, price, stock),
        )).fetchone()
        await conn.commit()
    return row["id"]


async def fetch_one(sql: str, params=()):
    async with db.pool().connection() as conn:
        return await (await conn.execute(sql, params)).fetchone()


async def fetch_all(sql: str, params=()):
    async with db.pool().connection() as conn:
        return await (await conn.execute(sql, params)).fetchall()
