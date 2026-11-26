from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.schemas import ProfileUpdateBody, RefreshBody, TokenPair, WechatLoginBody
from app.security.jwt_auth import create_access_token, create_refresh_token, current_user, rotate_refresh
from app.services import invite as invite_svc
from app.services.wechat import code2session

router = APIRouter(prefix="/api/auth", tags=["认证"])


@router.post("/wechat", response_model=TokenPair)
async def login(body: WechatLoginBody, session: AsyncSession = Depends(get_session)):
    """仅 wx.login code → openid，不采集手机号 / 账号密码。"""
    data = await code2session(body.code)
    openid = data["openid"]
    result = await session.exec(select(User).where(User.openid == openid))
    user = result.first()
    is_new = user is None
    nick = (body.nickname or "").strip()[:64]
    if user is None:
        user = User(openid=openid, nickname=nick or "微信用户")
        session.add(user)
        await session.commit()
        await session.refresh(user)
    elif nick and (not user.nickname or user.nickname == "微信用户"):
        user.nickname = nick
        session.add(user)
    await invite_svc.ensure_invite_code(session, user)
    if is_new:
        try:
            from app.services import marketing as marketing_svc

            await marketing_svc.grant_register_coupons(session, user.id or 0)
        except Exception:
            pass
        try:
            await invite_svc.bind_invite_on_register(
                session, invitee=user, invite_code=body.invite_code or ""
            )
            await session.commit()
        except Exception:
            pass
    else:
        await session.commit()
    access = create_access_token(user.id or 0)
    refresh = await create_refresh_token(session, user.id or 0)
    return TokenPair(access_token=access, refresh_token=refresh)


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshBody, session: AsyncSession = Depends(get_session)):
    access, refresh_token = await rotate_refresh(session, body.refresh_token)
    return TokenPair(access_token=access, refresh_token=refresh_token)


@router.get("/me")
async def me(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    code = await invite_svc.ensure_invite_code(session, user)
    await session.commit()
    return {
        "id": user.id,
        "nickname": user.nickname,
        "face_status": user.face_status,
        "is_staff_cloud": user.is_staff_cloud,
        "invite_code": code,
        "invited_by_user_id": user.invited_by_user_id,
        "need_nickname": not user.nickname or user.nickname == "微信用户",
    }


@router.patch("/profile")
async def update_profile(
    body: ProfileUpdateBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """微信昵称填写能力：作为用户名，不采集头像。"""
    if body.nickname is not None:
        name = body.nickname.strip()
        if name:
            user.nickname = name[:64]
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return {
        "id": user.id,
        "nickname": user.nickname,
        "face_status": user.face_status,
        "need_nickname": not user.nickname or user.nickname == "微信用户",
    }
