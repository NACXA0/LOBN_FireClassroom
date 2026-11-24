from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.schemas import RefreshBody, TokenPair, WechatLoginBody
from app.security.jwt_auth import create_access_token, create_refresh_token, current_user, rotate_refresh
from app.services.wechat import code2session

router = APIRouter(prefix="/api/auth", tags=["认证"])


@router.post("/wechat", response_model=TokenPair)
async def login(body: WechatLoginBody, session: AsyncSession = Depends(get_session)):
    data = await code2session(body.code)
    openid = data["openid"]
    result = await session.exec(select(User).where(User.openid == openid))
    user = result.first()
    if user is None:
        user = User(openid=openid, nickname="学员")
        session.add(user)
        await session.commit()
        await session.refresh(user)
    access = create_access_token(user.id or 0)
    refresh = await create_refresh_token(session, user.id or 0)
    return TokenPair(access_token=access, refresh_token=refresh)


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshBody, session: AsyncSession = Depends(get_session)):
    access, refresh_token = await rotate_refresh(session, body.refresh_token)
    return TokenPair(access_token=access, refresh_token=refresh_token)


@router.get("/me")
async def me(user: User = Depends(current_user)):
    return {
        "id": user.id,
        "nickname": user.nickname,
        "face_status": user.face_status,
        "is_staff_cloud": user.is_staff_cloud,
    }
