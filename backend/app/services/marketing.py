from __future__ import annotations

import uuid

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.adapters.douyin import DouyinAdapter
from app.adapters.meituan import MeituanAdapter
from app.adapters.self_voucher import SelfVoucherAdapter
from app.models import Coupon, Product, UserCoupon, Voucher
from app.services import ledger, shop as shop_svc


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
    await session.commit()
    return {"ok": True, "gift_minutes": coupon.gift_minutes}


async def redeem_voucher(session: AsyncSession, user_id: int, code: str) -> dict:
    result = await session.exec(select(Voucher).where(Voucher.code == code))
    voucher = result.first()
    if voucher is None:
        raise HTTPException(404, "券不存在")
    if voucher.status == "voided":
        raise HTTPException(400, "券已作废")
    if voucher.status == "used":
        raise HTTPException(409, "券已使用")
    adapter = ADAPTERS.get(voucher.platform)
    if adapter is None:
        raise HTTPException(400, "不支持的平台")
    ok, msg = await adapter.redeem(voucher)
    if not ok:
        raise HTTPException(503, msg)

    # 条件更新防并发
    if voucher.status != "unused":
        raise HTTPException(409, "券已使用")
    voucher.status = "used"
    voucher.bound_user_id = user_id

    # 新路径：绑定商品或单次体验 → 0 元成单发权益
    product_id = voucher.product_id
    if voucher.grant_kind == "trial_once" and not product_id:
        trial = (
            await session.exec(
                select(Product).where(
                    Product.kind == "session_pack",
                    Product.visit_count == 1,
                    Product.enabled == True,  # noqa: E712
                ).order_by(Product.id)
            )
        ).first()
        if trial is None:
            # 临时建一个 0 元单次体验商品
            trial = Product(
                kind="session_pack",
                title="单次体验",
                price_fen=0,
                visit_count=1,
                enabled=True,
                sort_order=0,
            )
            session.add(trial)
            await session.flush()
        product_id = trial.id

    if product_id:
        key = f"voucher:{voucher.id}"
        out = await shop_svc.place_order(
            session,
            user_id=user_id,
            product_id=product_id,
            idempotency_key=key,
            source="voucher",
            voucher_id=voucher.id,
            amount_override=0,
        )
        product = await session.get(Product, product_id)
        return {
            "ok": True,
            "message": out.get("message") or f"已获得：{(product.title if product else '权益')}",
            "product_title": product.title if product else "",
            "order": out,
        }

    # 遗留：分钟券
    if voucher.minutes > 0:
        await ledger.purchase(session, user_id, voucher.minutes, key=f"voucher:{voucher.id}")
    await session.commit()
    return {
        "ok": True,
        "minutes": voucher.minutes,
        "session": voucher.session,
        "message": "核销成功（已入账分钟，建议改发商品券）",
    }


async def void_voucher(session: AsyncSession, voucher_id: int) -> Voucher:
    row = await session.get(Voucher, voucher_id)
    if row is None:
        raise HTTPException(404, "券不存在")
    if row.status == "used":
        raise HTTPException(400, "已核销不可作废")
    row.status = "voided"
    await session.commit()
    await session.refresh(row)
    return row


async def ensure_demo_vouchers(session: AsyncSession) -> None:
    result = await session.exec(select(Voucher).limit(1))
    if result.first():
        return
    await shop_svc.ensure_demo_products(session)
    products = await shop_svc.list_products(session, enabled_only=True)
    trial = next((p for p in products if p.kind == "session_pack" and p.visit_count == 1), None)
    if trial:
        session.add(
            Voucher(
                code="TRIAL1",
                platform="self",
                minutes=0,
                product_id=trial.id,
                grant_kind="product",
            )
        )
    session.add(Coupon(code="WELCOME30", title="新客赠送30分钟（遗留）", gift_minutes=30))
    await session.commit()
