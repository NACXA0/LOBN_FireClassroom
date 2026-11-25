from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.security.jwt_auth import current_user_optional
from app.services import attendance as attendance_svc

router = APIRouter(tags=["排行积分"])


@router.get("/api/rank")
async def rank(
    session: AsyncSession = Depends(get_session),
    user: User | None = Depends(current_user_optional),
):
    return await attendance_svc.rank_week(session, me_id=user.id if user else None)


@router.get("/api/points/me")
async def points_me(
    user: User = Depends(current_user_optional),
    session: AsyncSession = Depends(get_session),
):
    if user is None:
        return {"enabled": False, "balance": 0, "items": [], "need_login": True}
    return await attendance_svc.points_me(session, user.id or 0)
