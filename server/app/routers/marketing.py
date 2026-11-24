from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.schemas import RedeemBody
from app.security.jwt_auth import current_user
from app.services import marketing

router = APIRouter(prefix="/api/marketing", tags=["营销"])


@router.post("/coupons/claim")
async def claim(body: RedeemBody, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    row = await marketing.claim_coupon(session, user.id or 0, body.code)
    return {"ok": True, "user_coupon_id": row.id}


@router.post("/coupons/{user_coupon_id}/use")
async def use_coupon(user_coupon_id: int, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    return await marketing.use_coupon(session, user.id or 0, user_coupon_id)


@router.post("/vouchers/redeem")
async def redeem(body: RedeemBody, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    return await marketing.redeem_voucher(session, user.id or 0, body.code)
