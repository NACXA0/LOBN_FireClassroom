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
    优先订阅（记每日次数），否则扣 1 次次卡并打开 VisitWindow。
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
                select(Entitlement).where(
                    Entitlement.user_id == user_id,
                    Entitlement.kind == "subscription",
                    Entitlement.status == "active",
                    Entitlement.expire_ts >= now,
                ).order_by(Entitlement.expire_ts)
            )
        ).all()
    )
    for ent in subs:
        product = await session.get(Product, ent.product_id)
        if product and sid and not product_allows_store(product.store_ids, sid):
            continue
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
                select(Entitlement).where(
                    Entitlement.user_id == user_id,
                    Entitlement.kind == "session_pack",
                    Entitlement.status == "active",
                    Entitlement.remaining > 0,
                ).order_by(Entitlement.id)
            )
        ).all()
    )
    usable = []
    for ent in packs:
        product = await session.get(Product, ent.product_id)
        if product and sid and not product_allows_store(product.store_ids, sid):
            continue
        usable.append(ent)
    if not usable:
        raise HTTPException(402, "请先购买次卡或订阅（当前门店不可用）")

    ent = usable[0]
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
    """取消未开门预约时退回一次次卡。订阅每日次数也回退。"""
    if entitlement_id:
        ent = await session.get(Entitlement, entitlement_id)
        if ent and ent.kind == "session_pack":
            ent.remaining += 1
            if ent.status == "exhausted":
                ent.status = "active"
        elif ent and ent.kind == "subscription" and ent.used_today > 0:
            ent.used_today -= 1
    if visit_window_id:
        vw = await session.get(VisitWindow, visit_window_id)
        if vw:
            await session.delete(vw)
    await session.flush()
