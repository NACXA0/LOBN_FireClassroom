from __future__ import annotations

import time
import uuid

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import RefreshToken, User

_bearer = HTTPBearer(auto_error=False)


def create_access_token(user_id: int) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + 7200, "typ": "access"},
        settings.jwt_secret,
        algorithm="HS256",
    )


async def create_refresh_token(session: AsyncSession, user_id: int) -> str:
    jti = str(uuid.uuid4())
    exp = time.time() + 14 * 86400
    session.add(RefreshToken(jti=jti, user_id=user_id, expires_at=exp, revoked=False))
    await session.commit()
    return jwt.encode(
        {"sub": str(user_id), "jti": jti, "exp": int(exp), "typ": "refresh"},
        settings.jwt_refresh_secret,
        algorithm="HS256",
    )


async def current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> User:
    if cred is None:
        raise HTTPException(401, "未登录")
    try:
        data = jwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"])
        if data.get("typ") != "access":
            raise HTTPException(401, "令牌类型错误")
        user_id = int(data["sub"])
    except Exception as exc:
        raise HTTPException(401, "令牌无效") from exc
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(401, "用户不存在")
    return user


async def current_user_optional(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> User | None:
    if cred is None:
        return None
    try:
        return await current_user(cred, session)
    except HTTPException:
        return None


async def rotate_refresh(session: AsyncSession, token: str) -> tuple[str, str]:
    try:
        data = jwt.decode(token, settings.jwt_refresh_secret, algorithms=["HS256"])
    except Exception as exc:
        raise HTTPException(401, "刷新令牌无效") from exc
    jti = data.get("jti")
    row = await session.get(RefreshToken, jti)
    if row is None or row.revoked or row.expires_at < time.time():
        raise HTTPException(401, "刷新令牌已失效")
    row.revoked = True
    user_id = int(data["sub"])
    access = create_access_token(user_id)
    refresh = await create_refresh_token(session, user_id)
    await session.commit()
    return access, refresh
