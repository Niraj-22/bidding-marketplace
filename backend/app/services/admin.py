"""Seller/admin side: create and edit listings."""

import json
from datetime import UTC, datetime

from psycopg.errors import CheckViolation

from app.errors import AppError, forbidden, not_found
from app.schemas import ProductIn

# Fields that decide how an auction is priced: frozen once the first bid exists.
FROZEN_AFTER_FIRST_BID = ("listing_type", "starting_price", "reserve_price", "min_increment",
                          "buy_now_price", "start_at")


def _validate(p: ProductIn) -> None:
    if p.listing_type == "fixed":
        if p.price is None:
            raise AppError(422, "invalid_listing", "A fixed-price item needs a price")
        return
    missing = [f for f in ("starting_price", "min_increment", "start_at", "end_at")
               if getattr(p, f) is None]
    if missing:
        raise AppError(422, "invalid_listing", "An auction needs: " + ", ".join(missing))
    if p.end_at <= p.start_at:
        raise AppError(422, "invalid_listing", "The end time must be after the start time")
    if p.end_at <= datetime.now(UTC):
        raise AppError(422, "invalid_listing", "The end time must be in the future")
    if p.reserve_price is not None and p.reserve_price < p.starting_price:
        raise AppError(422, "invalid_listing", "The reserve cannot be below the starting price")
    if p.listing_type == "auction_buy_now":
        if p.buy_now_price is None:
            raise AppError(422, "invalid_listing", "An auction with Buy-Now needs a Buy-Now price")
        if p.buy_now_price <= p.starting_price:
            raise AppError(422, "invalid_listing", "Buy-Now must be above the starting price")
    elif p.buy_now_price is not None:
        raise AppError(422, "invalid_listing", "Buy-Now price only applies to 'auction_buy_now'")


def _columns(p: ProductIn) -> dict:
    fixed = p.listing_type == "fixed"
    return {
        "category_id": p.category_id, "title": p.title.strip(), "description": p.description.strip(),
        "specs": json.dumps(p.specs), "tags": [t.strip().lower() for t in p.tags if t.strip()],
        "listing_type": p.listing_type,
        "price": p.price if fixed else None,
        "stock": p.stock if fixed else 1,
        "starting_price": None if fixed else p.starting_price,
        "reserve_price": None if fixed else p.reserve_price,
        "min_increment": None if fixed else p.min_increment,
        "buy_now_price": p.buy_now_price if p.listing_type == "auction_buy_now" else None,
        "start_at": None if fixed else p.start_at,
        "end_at": None if fixed else p.end_at,
    }


async def _set_images(conn, product_id: int, images: list[str]) -> None:
    await conn.execute("DELETE FROM product_images WHERE product_id=%s", (product_id,))
    for pos, url in enumerate(images):
        await conn.execute(
            "INSERT INTO product_images (product_id, url, position) VALUES (%s,%s,%s)",
            (product_id, url, pos),
        )


async def create_product(conn, seller_id: int, p: ProductIn) -> int:
    _validate(p)
    c = _columns(p)
    names = list(c)
    try:
        async with conn.transaction():
            row = await (await conn.execute(
                f"INSERT INTO products (seller_id, {', '.join(names)}) "
                f"VALUES (%s, {', '.join(['%s'] * len(names))}) RETURNING id",
                [seller_id, *c.values()],
            )).fetchone()
            images = p.images or [f"/media/placeholder/{row['id']}/0.svg"]
            await _set_images(conn, row["id"], images)
    except CheckViolation as e:
        raise AppError(422, "invalid_listing", f"Listing rejected by the database: {e.diag.constraint_name}") from None
    return row["id"]


async def update_product(conn, user: dict, product_id: int, p: ProductIn) -> int:
    async with conn.transaction():
        cur = await conn.execute(
            "SELECT seller_id, status, bid_count, listing_type, starting_price, reserve_price, "
            "min_increment, buy_now_price, start_at, end_at FROM products WHERE id=%s FOR UPDATE",
            (product_id,),
        )
        old = await cur.fetchone()
        if not old:
            raise not_found("Product")
        if old["seller_id"] != user["id"]:
            raise forbidden("You can only edit your own listings")
        if old["status"] != "active":
            raise AppError(409, "closed", "A closed listing cannot be edited")
        _validate_basic(p)
        new = _columns(p)
        if old["bid_count"] > 0:
            changed = [f for f in FROZEN_AFTER_FIRST_BID if new[f] != old[f]]
            if changed:
                raise AppError(409, "bids_exist",
                               "Bids have been placed, so these can no longer change: " + ", ".join(changed))
        sets = ", ".join(f"{k}=%s" for k in new)
        try:
            await conn.execute(f"UPDATE products SET {sets} WHERE id=%s", [*new.values(), product_id])
        except CheckViolation as e:
            raise AppError(422, "invalid_listing", f"Listing rejected by the database: {e.diag.constraint_name}") from None
        if p.images:
            await _set_images(conn, product_id, p.images)
    return product_id


def _validate_basic(p: ProductIn) -> None:
    """Same as _validate but an existing, already-running auction may keep its (past) start."""
    if p.listing_type == "fixed":
        _validate(p)
        return
    if p.start_at and p.end_at and p.end_at <= p.start_at:
        raise AppError(422, "invalid_listing", "The end time must be after the start time")
    if p.end_at and p.end_at <= datetime.now(UTC):
        raise AppError(422, "invalid_listing", "The end time must be in the future")
    if p.listing_type == "auction_buy_now" and p.buy_now_price is None:
        raise AppError(422, "invalid_listing", "An auction with Buy-Now needs a Buy-Now price")


async def list_own(conn, seller_id: int) -> list[dict]:
    cur = await conn.execute(
        """SELECT p.id, p.title, p.listing_type, p.status, p.price, p.stock, p.starting_price,
                  p.reserve_price, p.current_bid, p.bid_count, p.end_at, c.name AS category
           FROM products p JOIN categories c ON c.id = p.category_id
           WHERE p.seller_id=%s ORDER BY p.created_at DESC, p.id DESC""",
        (seller_id,),
    )
    return await cur.fetchall()
