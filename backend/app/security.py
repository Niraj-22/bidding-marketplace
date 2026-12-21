from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from app.config import get_settings

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError:
        return False


def make_token(user_id: int, role: str) -> str:
    s = get_settings()
    exp = datetime.now(UTC) + timedelta(hours=s.jwt_ttl_hours)
    return jwt.encode({"sub": str(user_id), "role": role, "exp": exp}, s.jwt_secret, "HS256")


def read_token(token: str) -> int | None:
    try:
        data = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return int(data["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def mask_name(name: str) -> str:
    """'Rohit' -> 'R***t'. Keeps bidders recognisable to themselves but not to others."""
    name = (name.strip().split() or ["?"])[0]  # first name only
    if len(name) <= 2:
        return (name[:1] or "?") + "***"
    return f"{name[0]}***{name[-1]}"
