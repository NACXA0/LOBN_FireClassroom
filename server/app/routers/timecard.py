from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import User
from app.schemas import PurchaseBody
from app.security.jwt_auth import current_user
from app.services import ledger

router = APIRouter(prefix="/api/timecard", tags=["时长卡"])


@router.get("/balance")
async def balance(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    acc = await ledger.ensure_account(session, user.id or 0)
    await session.commit()
    return {"balance_minutes": acc.balance_minutes, "frozen_minutes": acc.frozen_minutes}


@router.get("/packages")
async def packages():
    return {
        "items": [
            {"id": "p60", "minutes": 60, "price_fen": 3000, "title": "1小时卡"},
            {"id": "p300", "minutes": 300, "price_fen": 12000, "title": "5小时卡（优惠）"},
        ]
    }


@router.post("/purchase")
async def purchase(body: PurchaseBody, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    if not settings.simulate_payment:
        raise HTTPException(501, "微信支付尚未配置，请联系管理员")
    acc = await ledger.purchase(session, user.id or 0, body.minutes, body.idempotency_key)
    await session.commit()
    return {"ok": True, "balance_minutes": acc.balance_minutes, "simulated": True}
