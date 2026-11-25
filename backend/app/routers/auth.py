from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.schemas import ProfileUpdateBody, RefreshBody, TokenPair, WechatLoginBody
from app.security.jwt_auth import create_access_token, create_refresh_token, current_user, rotate_refresh
from app.services.wechat import code2session

router = APIRouter(prefix="/api/auth", tags=["认证"])


@router.post("/wechat", response_model=TokenPair)
async def login(body: WechatLoginBody, session: AsyncSession = Depends(get_session)):
    """仅 wx.login code → openid，不采集手机号 / 账号密码。"""
    data = await code2session(body.code)
    openid = data["openid"]
    result = await session.exec(select(User).where(User.openid == openid))
    user = result.first()
    if user is None:
        user = User(openid=openid, nickname="微信用户")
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
        "avatar_url": user.avatar_url or "",
        "face_status": user.face_status,
        "is_staff_cloud": user.is_staff_cloud,
    }


@router.patch("/profile")
async def update_profile(
    body: ProfileUpdateBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """可选：微信头像昵称填写能力写入资料，仍不要求手机号。"""
    if body.nickname is not None:
        name = body.nickname.strip()
        if name:
            user.nickname = name[:64]
    if body.avatar_url is not None:
        user.avatar_url = (body.avatar_url or "")[:512]
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return {
        "id": user.id,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url or "",
        "face_status": user.face_status,
    }
