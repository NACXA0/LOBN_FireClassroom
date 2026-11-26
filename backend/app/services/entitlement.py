from __future__ import annotations

import time

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Entitlement, VisitWindow
from app.services.site_settings import local_dt, shanghai_day_bounds


def _day_str(ts: float | None = None) -> str:
    return local_dt(ts).strftime("%Y-%m-%d")


async def consume_for_booking(
    session: AsyncSession,
    *,
    user_id: int,
    cfg,
    store_id: int | None = None,
) -> tuple[Entitlement, VisitWindow | None]:
    """
    优先订阅（有效期内），否则扣天卡一天（同日多次不重复扣）。
    须在容量写锁事务内调用。商品 store_ids 限制当前店时跳过。
    """
    from app.models import Product
    from app.services.stores import product_allows_store

    now = time.time()
    day = _day_str(now)
    sid = int(store_id) if store_id else 0

    subs = list(
        (
            await session.exec(
                select(Entitlement)
                .where(
                    Entitlement.user_id == user_id,
                    Entitlement.kind == "subscription",
                    Entitlement.status == "active",
                    Entitlement.expire_ts >= now,
                )
                .order_by(Entitlement.expire_ts)
            )
        ).all()
    )
    for ent in subs:
        product = await session.get(Product, ent.product_id)
        if product and sid and not product_allows_store(product.store_ids, sid):
            continue
        # 订阅：有效期内可预约；daily_visits=0 表示不限日次
        daily_cap = int(product.daily_visits) if product else 0
        if ent.used_on_day != day:
            ent.used_on_day = day
            ent.used_today = 0
        if daily_cap > 0 and ent.used_today >= daily_cap:
            continue
        ent.used_today += 1
        await session.flush()
        return ent, None

    packs = list(
        (
            await session.exec(
                select(Entitlement)
                .where(
                    Entitlement.user_id == user_id,
                    Entitlement.kind == "session_pack",
                    Entitlement.status == "active",
                    Entitlement.remaining > 0,
                )
                .order_by(Entitlement.id)
            )
        ).all()
    )
    usable: list[Entitlement] = []
    for ent in packs:
        product = await session.get(Product, ent.product_id)
        if product and sid and not product_allows_store(product.store_ids, sid):
            continue
        # 天卡有效期：expire_ts>0 时须未过期（旧次卡 expire_ts=0 仍按次数扣）
        if ent.expire_ts and ent.expire_ts < now:
            ent.status = "expired"
            continue
        usable.append(ent)
    if not usable:
        raise HTTPException(402, "请先购买天卡或订阅（当前门店不可用）")

    ent = usable[0]
    product = await session.get(Product, ent.product_id)
    # 新天卡：同日已扣过则不再减 remaining；旧次卡（无 expire 且无 used_on_day 语义）每次减 1
    is_day_pass = bool(ent.expire_ts) or (product is not None and int(product.valid_days or 0) > 0)
    if is_day_pass:
        if ent.used_on_day == day and ent.used_today > 0:
            await session.flush()
            return ent, None
        ent.used_on_day = day
        ent.used_today = 1
        ent.remaining -= 1
    else:
        ent.remaining -= 1

    if ent.remaining <= 0:
        ent.status = "exhausted"
        ent.remaining = 0

    hours = max(0, int(getattr(cfg, "session_valid_hours", 0) or 0))
    _, day_end = shanghai_day_bounds(now)
    if hours > 0:
        end_ts = min(now + hours * 3600, day_end)
    else:
        end_ts = day_end
    window = VisitWindow(
        user_id=user_id,
        entitlement_id=ent.id or 0,
        start_ts=now,
        end_ts=end_ts,
    )
    session.add(window)
    await session.flush()
    return ent, window


async def refund_session_visit(
    session: AsyncSession, *, entitlement_id: int | None, visit_window_id: int | None
) -> None:
    """取消未开门预约时退回一天天卡。订阅每日次数也回退。"""
    if entitlement_id:
        ent = await session.get(Entitlement, entitlement_id)
        if ent and ent.kind == "session_pack":
            day = _day_str()
            if ent.used_on_day == day and ent.used_today > 0:
                ent.used_today = 0
                ent.remaining += 1
            else:
                ent.remaining += 1
            if ent.status == "exhausted":
                ent.status = "active"
        elif ent and ent.kind == "subscription" and ent.used_today > 0:
            ent.used_today -= 1
    if visit_window_id:
        vw = await session.get(VisitWindow, visit_window_id)
        if vw:
            await session.delete(vw)
