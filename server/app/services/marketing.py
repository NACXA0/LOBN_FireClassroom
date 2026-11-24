from __future__ import annotations

import uuid

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.adapters.douyin import DouyinAdapter
from app.adapters.meituan import MeituanAdapter
from app.adapters.self_voucher import SelfVoucherAdapter
from app.models import Coupon, UserCoupon, Voucher
from app.services import ledger


ADAPTERS = {
    "self": SelfVoucherAdapter(),
    "meituan": MeituanAdapter(),
    "douyin": DouyinAdapter(),
}


async def claim_coupon(session: AsyncSession, user_id: int, code: str) -> UserCoupon:
    result = await session.exec(select(Coupon).where(Coupon.code == code, Coupon.enabled == True))  # noqa: E712
    coupon = result.first()
    if coupon is None:
        raise HTTPException(404, "优惠券不存在")
    row = UserCoupon(user_id=user_id, coupon_id=coupon.id or 0, status="claimed")
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def use_coupon(session: AsyncSession, user_id: int, user_coupon_id: int) -> dict:
    uc = await session.get(UserCoupon, user_coupon_id)
    if uc is None or uc.user_id != user_id or uc.status != "claimed":
        raise HTTPException(400, "优惠券不可用")
    coupon = await session.get(Coupon, uc.coupon_id)
    if coupon is None:
        raise HTTPException(404, "优惠券不存在")
    uc.status = "used"
    key = f"coupon:{uc.id}"
    await ledger.purchase(session, user_id, coupon.gift_minutes, key)
    # purchase 增加余额；改写流水 kind 语义上已是 gift——此处用 gift idempotency
    await session.commit()
    return {"ok": True, "gift_minutes": coupon.gift_minutes}


async def redeem_voucher(session: AsyncSession, user_id: int, code: str) -> dict:
    result = await session.exec(select(Voucher).where(Voucher.code == code))
    voucher = result.first()
    if voucher is None:
        raise HTTPException(404, "团购券不存在")
    adapter = ADAPTERS.get(voucher.platform)
    if adapter is None:
        raise HTTPException(400, "不支持的平台")
    ok, msg = await adapter.redeem(voucher)
    if not ok:
        raise HTTPException(503, msg)
    if voucher.status == "used":
        raise HTTPException(409, "券已核销")
    voucher.status = "used"
    voucher.bound_user_id = user_id
    if voucher.minutes > 0:
        await ledger.purchase(session, user_id, voucher.minutes, key=f"voucher:{voucher.id}")
    await session.commit()
    return {
        "ok": True,
        "minutes": voucher.minutes,
        "session": voucher.session,
        "message": "核销成功，开门须由总控授权，本接口不含门禁地址",
    }


async def ensure_demo_vouchers(session: AsyncSession) -> None:
    result = await session.exec(select(Voucher).limit(1))
    if result.first():
        return
    session.add(Voucher(code="SELF100", platform="self", minutes=100, session=False))
    session.add(Coupon(code="WELCOME30", title="新客赠送30分钟", gift_minutes=30))
    await session.commit()
