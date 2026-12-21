"""Bids, cart, checkout, orders."""

from fastapi import APIRouter, Depends

from app.deps import current_user, get_conn
from app.schemas import BidIn, CartAddIn, CartQtyIn, PaymentIn, ProxyIn
from app.services import bidding, checkout

router = APIRouter(prefix="/api", tags=["trading"])


@router.post("/products/{product_id}/bids")
async def place_bid(product_id: int, body: BidIn, conn=Depends(get_conn), user=Depends(current_user)):
    return await bidding.place_bid(conn, product_id, user["id"], body.amount)


@router.put("/products/{product_id}/proxy")
async def set_proxy(product_id: int, body: ProxyIn, conn=Depends(get_conn), user=Depends(current_user)):
    return await bidding.set_proxy_bid(conn, product_id, user["id"], body.max_amount)


@router.get("/cart")
async def cart(conn=Depends(get_conn), user=Depends(current_user)):
    return await checkout.get_cart(conn, user["id"])


@router.post("/cart", status_code=201)
async def cart_add(body: CartAddIn, conn=Depends(get_conn), user=Depends(current_user)):
    await checkout.add_to_cart(conn, user["id"], body.product_id, body.qty)
    return await checkout.get_cart(conn, user["id"])


@router.put("/cart/{product_id}")
async def cart_qty(product_id: int, body: CartQtyIn, conn=Depends(get_conn), user=Depends(current_user)):
    await checkout.set_cart_qty(conn, user["id"], product_id, body.qty)
    return await checkout.get_cart(conn, user["id"])


@router.delete("/cart/{product_id}")
async def cart_remove(product_id: int, conn=Depends(get_conn), user=Depends(current_user)):
    await checkout.set_cart_qty(conn, user["id"], product_id, 0)
    return await checkout.get_cart(conn, user["id"])


@router.post("/checkout")
async def do_checkout(body: PaymentIn, conn=Depends(get_conn), user=Depends(current_user)):
    return await checkout.checkout(conn, user["id"], body.card_number)


@router.get("/orders")
async def orders(conn=Depends(get_conn), user=Depends(current_user)):
    return await checkout.list_orders(conn, user["id"])


@router.get("/me/wins")
async def wins(conn=Depends(get_conn), user=Depends(current_user)):
    """Auctions the user won. `status` is pending_payment until they press Pay Now."""
    return await checkout.list_orders(conn, user["id"], wins_only=True)


@router.post("/orders/{order_id}/pay")
async def pay(order_id: int, body: PaymentIn, conn=Depends(get_conn), user=Depends(current_user)):
    return await checkout.pay_order(conn, user["id"], order_id, body.card_number)


@router.get("/me/bids")
async def my_bids(conn=Depends(get_conn), user=Depends(current_user)):
    """Auctions the user has bid on, with whether they are currently winning."""
    cur = await conn.execute(
        """SELECT p.id AS product_id, p.title, p.status, p.end_at, p.current_bid,
                  max(b.amount) AS my_best, (p.leader_id = %s) AS leading,
                  (SELECT url FROM product_images i WHERE i.product_id = p.id
                     ORDER BY position LIMIT 1) AS image
           FROM bids b JOIN products p ON p.id = b.product_id
           WHERE b.bidder_id = %s GROUP BY p.id ORDER BY p.end_at DESC""",
        (user["id"], user["id"]),
    )
    return await cur.fetchall()
