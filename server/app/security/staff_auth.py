from __future__ import annotations

import hashlib
import hmac
import time

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

_bearer = HTTPBearer(auto_error=False)
_SALT = b"lobn-staff-v1"
_ROUNDS = 120000


def hash_staff_password(password: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), _SALT, _ROUNDS).hex()


def verify_staff_password(password: str) -> bool:
    expected = settings.staff_password_hash.encode()
    got = hash_staff_password(password).encode()
    return hmac.compare_digest(expected, got)


def create_staff_token(username: str) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": username, "iat": now, "exp": now + 8 * 3600, "typ": "staff"},
        settings.jwt_secret,
        algorithm="HS256",
    )


async def current_staff(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    if cred is None:
        raise HTTPException(401, "未登录")
    try:
        data = jwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"])
        if data.get("typ") != "staff":
            raise HTTPException(403, "需要店员令牌")
        username = str(data["sub"])
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(401, "令牌无效") from exc
    if username != settings.staff_username:
        raise HTTPException(401, "店员不存在")
    return username
