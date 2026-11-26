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


async def _fulfill_coupon_product(
    session: AsyncSession, *, user_id: int, coupon: Coupon, idem_suffix: str
) -> dict:
    """把券绑的天卡/订阅发到学员；无 product 的遗留券走分钟账本。"""
    if coupon.product_id:
        product = await session.get(Product, coupon.product_id)
        if product is None or product.kind not in ("session_pack", "subscription"):
            raise HTTPException(400, "优惠券未绑定可用的天卡或订阅")
        result = await shop_svc.place_order(
            session,
            user_id=user_id,
            product_id=int(product.id or 0),
            idempotency_key=f"coupon:{coupon.id}:{idem_suffix}",
            source="campaign",
            amount_override=0,
        )
        return {"ok": True, "product_id": product.id, "entitlement_id": result.get("entitlement_id")}
    if coupon.gift_minutes > 0:
        await ledger.purchase(session, user_id, coupon.gift_minutes, f"coupon-legacy:{idem_suffix}")
        return {"ok": True, "gift_minutes": coupon.gift_minutes}
    raise HTTPException(400, "优惠券未配置发放内容")


async def claim_coupon(session: AsyncSession, user_id: int, code: str) -> dict:
    """输入券码领取：立刻发放权益（天卡/订阅）。"""
    code = (code or "").strip()
    result = await session.exec(
        select(Coupon).where(
            Coupon.code == code,
            Coupon.enabled == True,  # noqa: E712
            Coupon.grant_mode == "code",
        )
    )
    coupon = result.first()
    if coupon is None:
        raise HTTPException(404, "优惠券不存在")
    existing = (
        await session.exec(
            select(UserCoupon).where(UserCoupon.user_id == user_id, UserCoupon.coupon_id == coupon.id)
        )
    ).first()
    if existing:
        raise HTTPException(409, "已领取过该券")
    row = UserCoupon(user_id=user_id, coupon_id=coupon.id or 0, status="used")
    session.add(row)
    await session.flush()
    out = await _fulfill_coupon_product(
        session, user_id=user_id, coupon=coupon, idem_suffix=f"u{user_id}:uc{row.id}"
    )
    await session.commit()
    await session.refresh(row)
    return {"user_coupon_id": row.id, **out}


async def use_coupon(session: AsyncSession, user_id: int, user_coupon_id: int) -> dict:
    """遗留：已领取未使用的分钟券核销。"""
    uc = await session.get(UserCoupon, user_coupon_id)
    if uc is None or uc.user_id != user_id or uc.status != "claimed":
        raise HTTPException(400, "优惠券不可用")
    coupon = await session.get(Coupon, uc.coupon_id)
    if coupon is None:
        raise HTTPException(404, "优惠券不存在")
    uc.status = "used"
    out = await _fulfill_coupon_product(
        session, user_id=user_id, coupon=coupon, idem_suffix=f"use:{uc.id}"
    )
    await session.commit()
    return out


async def grant_register_coupons(session: AsyncSession, user_id: int) -> int:
    """注册触发：每位新用户各领一次。"""
    rows = list(
        (
            await session.exec(
                select(Coupon).where(
                    Coupon.enabled == True,  # noqa: E712
                    Coupon.grant_mode == "register",
                )
            )
        ).all()
    )
    n = 0
    for coupon in rows:
        if not coupon.product_id and not coupon.gift_minutes:
            continue
        exists = (
            await session.exec(
                select(UserCoupon).where(
                    UserCoupon.user_id == user_id, UserCoupon.coupon_id == coupon.id
                )
            )
        ).first()
        if exists:
            continue
        uc = UserCoupon(user_id=user_id, coupon_id=coupon.id or 0, status="used")
        session.add(uc)
        await session.flush()
        try:
            await _fulfill_coupon_product(
                session, user_id=user_id, coupon=coupon, idem_suffix=f"reg:u{user_id}:c{coupon.id}"
            )
            n += 1
        except HTTPException:
            continue
    if n:
        await session.commit()
    return n


async def grant_calendar_coupons(session: AsyncSession) -> int:
    """节日/定期：calendar_md=MM-DD，每年当天给全站用户各发一次（按日去重）。"""
    from app.models import User
    from app.services.site_settings import local_dt

    today = local_dt()
    md = today.strftime("%m-%d")
    day_key = today.strftime("%Y-%m-%d")
    coupons = list(
        (
            await session.exec(
                select(Coupon).where(
                    Coupon.enabled == True,  # noqa: E712
                    Coupon.grant_mode == "calendar",
                    Coupon.calendar_md == md,
                )
            )
        ).all()
    )
    if not coupons:
        return 0
    n = 0
    for coupon in coupons:
        if coupon.last_granted_day == day_key:
            continue
        if not coupon.product_id and not coupon.gift_minutes:
            continue
        last_id = 0
        while True:
            users = list(
                (
                    await session.exec(
                        select(User).where(User.id > last_id).order_by(User.id).limit(200)
                    )
                ).all()
            )
            if not users:
                break
            last_id = int(users[-1].id or last_id)
            for u in users:
                if not u.id:
                    continue
                exists = (
                    await session.exec(
                        select(UserCoupon).where(
                            UserCoupon.user_id == u.id,
                            UserCoupon.coupon_id == coupon.id,
                        )
                    )
                ).first()
                # 同一 calendar 券每年一次：用 ref 记在 idempotency，UserCoupon 按 coupon 终身一次
                # 节日券每年换年：用 year 拼进「虚拟」——若已有 used 且同年则跳过
                if exists:
                    # 允许每年再领：检查 created_at 是否同年
                    from datetime import datetime

                    created = datetime.fromtimestamp(exists.created_at)
                    if created.year == today.year:
                        continue
                uc = UserCoupon(user_id=u.id, coupon_id=coupon.id or 0, status="used")
                session.add(uc)
                await session.flush()
                try:
                    await _fulfill_coupon_product(
                        session,
                        user_id=u.id,
                        coupon=coupon,
                        idem_suffix=f"cal:{day_key}:u{u.id}:c{coupon.id}",
                    )
                    n += 1
                except HTTPException:
                    continue
            await session.commit()
        coupon.last_granted_day = day_key
        session.add(coupon)
        await session.commit()
    return n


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


async def ensure_demo_campaigns(session: AsyncSession) -> None:
    """注入可识别示例活动；上线前用 purge_demo 清除。"""
    await shop_svc.ensure_demo_products(session)
    existing = (
        await session.exec(select(Coupon).where(Coupon.is_demo == True).limit(1))  # noqa: E712
    ).first()
    if existing:
        return
    products = await shop_svc.list_products(session, enabled_only=True)
    trial = next((p for p in products if p.kind == "session_pack" and p.visit_count == 1), None)
    if not trial:
        return
    session.add(
        Coupon(
            code="DEMOCODE1",
            title="【示例】券码赠送天卡",
            product_id=trial.id,
            grant_mode="code",
            is_demo=True,
            enabled=True,
        )
    )
    session.add(
        Coupon(
            code="DEMOREG",
            title="【示例】注册赠送",
            product_id=trial.id,
            grant_mode="register",
            is_demo=True,
            enabled=True,
        )
    )
    session.add(
        Coupon(
            code="DEMOINV",
            title="【示例】邀请赠送",
            product_id=trial.id,
            grant_mode="invite",
            invite_reward_invitee=True,
            invitee_product_id=trial.id,
            is_demo=True,
            enabled=True,
        )
    )
    await session.commit()


# 兼容旧启动入口名
async def ensure_demo_vouchers(session: AsyncSession) -> None:
    await ensure_demo_campaigns(session)
