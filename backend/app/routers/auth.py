import asyncio

from fastapi import APIRouter, Depends, Response
from psycopg.errors import UniqueViolation

from app.config import get_settings
from app.deps import COOKIE, current_user, get_conn
from app.errors import AppError
from app.schemas import LoginIn, PasswordIn, ProfileIn, SignupIn
from app.security import hash_password, make_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_cookie(resp: Response, user: dict) -> None:
    s = get_settings()
    resp.set_cookie(
        COOKIE, make_token(user["id"], user["role"]), httponly=True, samesite="lax",
        secure=s.cookie_secure, max_age=s.jwt_ttl_hours * 3600, path="/",
    )


def _public(u: dict) -> dict:
    return {"id": u["id"], "email": u["email"], "name": u["name"], "role": u["role"]}


@router.post("/signup", status_code=201)
async def signup(body: SignupIn, resp: Response, conn=Depends(get_conn)):
    try:
        cur = await conn.execute(
            "INSERT INTO users (email, name, password_hash, role) VALUES (%s,%s,%s,'buyer') "
            "RETURNING id, email, name, role",
            (body.email, body.name.strip(), await asyncio.to_thread(hash_password, body.password)),
        )
    except UniqueViolation:
        raise AppError(409, "email_taken", "An account with this email already exists") from None
    user = await cur.fetchone()
    _set_cookie(resp, user)
    return _public(user)


@router.post("/login")
async def login(body: LoginIn, resp: Response, conn=Depends(get_conn)):
    cur = await conn.execute(
        "SELECT id, email, name, role, password_hash FROM users WHERE lower(email)=lower(%s)",
        (body.email.strip(),),
    )
    user = await cur.fetchone()
    if not user or not await asyncio.to_thread(verify_password, body.password, user["password_hash"]):
        raise AppError(401, "bad_credentials", "Wrong email or password")
    _set_cookie(resp, user)
    return _public(user)


@router.post("/logout", status_code=204)
async def logout(resp: Response):
    resp.delete_cookie(COOKIE, path="/")


@router.get("/me")
async def me(user: dict = Depends(current_user)):
    return _public(user)


@router.patch("/me")
async def update_profile(body: ProfileIn, conn=Depends(get_conn), user: dict = Depends(current_user)):
    cur = await conn.execute(
        "UPDATE users SET name=%s WHERE id=%s RETURNING id, email, name, role", (body.name.strip(), user["id"]))
    return _public(await cur.fetchone())


@router.post("/password", status_code=204)
async def change_password(body: PasswordIn, conn=Depends(get_conn), user: dict = Depends(current_user)):
    row = await (await conn.execute("SELECT password_hash FROM users WHERE id=%s", (user["id"],))).fetchone()
    if not await asyncio.to_thread(verify_password, body.current_password, row["password_hash"]):
        raise AppError(422, "wrong_password", "Your current password is not correct")
    await conn.execute("UPDATE users SET password_hash=%s WHERE id=%s",
                       (await asyncio.to_thread(hash_password, body.new_password), user["id"]))
