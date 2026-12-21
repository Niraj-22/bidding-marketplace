from fastapi import Depends, Request

from app import db
from app.errors import forbidden, unauthorized
from app.security import read_token

COOKIE = "session"


async def get_conn():
    async with db.pool().connection() as conn:
        yield conn


async def optional_user(request: Request, conn=Depends(get_conn)) -> dict | None:
    token = request.cookies.get(COOKIE)
    user_id = read_token(token) if token else None
    if user_id is None:
        return None
    cur = await conn.execute("SELECT id, email, name, role FROM users WHERE id=%s", (user_id,))
    return await cur.fetchone()


async def current_user(user: dict | None = Depends(optional_user)) -> dict:
    if user is None:
        raise unauthorized()
    return user


async def admin_user(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise forbidden("Only admins/sellers can do that")
    return user
