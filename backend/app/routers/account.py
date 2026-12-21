"""Things that belong to the signed-in user: notifications and the watchlist."""

from fastapi import APIRouter, Depends

from app.deps import current_user, get_conn
from app.schemas import ReadIn
from app.services import notifications, watchlist

router = APIRouter(prefix="/api", tags=["account"])


@router.get("/notifications")
async def list_notifications(conn=Depends(get_conn), user=Depends(current_user)):
    return await notifications.list_for(conn, user["id"])


@router.get("/notifications/unread-count")
async def unread_count(conn=Depends(get_conn), user=Depends(current_user)):
    return {"unread": await notifications.unread_count(conn, user["id"])}


@router.post("/notifications/read", status_code=204)
async def mark_read(body: ReadIn, conn=Depends(get_conn), user=Depends(current_user)):
    await notifications.mark_read(conn, user["id"], body.ids)


@router.get("/watchlist")
async def my_watchlist(conn=Depends(get_conn), user=Depends(current_user)):
    return await watchlist.list_cards(conn, user["id"])


@router.put("/watchlist/{product_id}", status_code=204)
async def watch(product_id: int, conn=Depends(get_conn), user=Depends(current_user)):
    await watchlist.add(conn, user["id"], product_id)


@router.delete("/watchlist/{product_id}", status_code=204)
async def unwatch(product_id: int, conn=Depends(get_conn), user=Depends(current_user)):
    await watchlist.remove(conn, user["id"], product_id)
