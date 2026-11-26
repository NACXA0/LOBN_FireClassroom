from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.schemas import RedeemBody
from app.security.jwt_auth import current_user
from app.services import marketing

router = APIRouter(prefix="/api/marketing", tags=["营销"])


@router.post("/coupons/claim")
async def claim(body: RedeemBody, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """活动券码领取（赠送天卡/订阅）。"""
    return await marketing.claim_coupon(session, user.id or 0, body.code)


@router.post("/campaigns/claim")
async def claim_campaign(
    body: RedeemBody, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
):
    return await marketing.claim_coupon(session, user.id or 0, body.code)


@router.post("/coupons/{user_coupon_id}/use")
async def use_coupon(
    user_coupon_id: int, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
):
    return await marketing.use_coupon(session, user.id or 0, user_coupon_id)


@router.post("/vouchers/redeem")
async def redeem_removed():
    """自建券已下线。"""
    raise HTTPException(410, "自建券已下线，请使用商城购买或活动领取")
