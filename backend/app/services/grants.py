from __future__ import annotations

import time
import uuid

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import Booking, Grant
from app.services import ledger


def new_grant_id() -> str:
    return f"g_{uuid.uuid4().hex[:12]}"


async def create_grant_for_booking(session: AsyncSession, booking: Booking) -> Grant:
    from app.services import site_settings as settings_svc

    cfg = await settings_svc.get_or_create(session)
    lead = cfg.grant_window_lead_sec or settings.grant_window_lead_sec
    grant = Grant(
        grant_id=new_grant_id(),
        user_id=booking.user_id,
        room_id=booking.room_id,
        source="booking",
        order_id=booking.order_id,
        window_start=booking.start_ts - lead,
        window_end=booking.end_ts,
        status="pending",
        correlation_id=booking.order_id,
    )
    session.add(grant)
    await session.flush()
    return grant


async def pending_grants(
    session: AsyncSession,
    within_minutes: int = 15,
    *,
    room_id: int | None = None,
) -> list[Grant]:
    """预取窗口内可开门授权（含已首次开门仍可再脉冲的 opened）。按教室过滤。"""
    now = time.time()
    until = now + within_minutes * 60
    clauses = [
        Grant.status.in_(["pending", "opened"]),
        Grant.window_start <= until,
        Grant.window_end >= now,
    ]
    if room_id is not None:
        clauses.append(Grant.room_id == int(room_id))
    result = await session.exec(select(Grant).where(*clauses))
    return list(result.all())


async def ack_grant(session: AsyncSession, grant_id: str, result: str, command_id: str, correlation_id: str) -> Grant:
    grant = await session.get(Grant, grant_id)
    if grant is None:
        raise ValueError("授权不存在")
    booking = None
    if grant.order_id:
        rows = await session.exec(select(Booking).where(Booking.order_id == grant.order_id))
        booking = rows.first()
    minutes = booking.minutes if booking else 0

    if result == "opened":
        if grant.status != "opened":
            grant.status = "opened"
            grant.opened_command_id = command_id
            # 旧分钟单才扣冻结；权益单无分钟钱包
            pay = (booking.pay_kind if booking else "") or "legacy_minutes"
            if pay in ("legacy_minutes", "minutes") and minutes > 0:
                await ledger.deduct_frozen(
                    session,
                    grant.user_id,
                    minutes,
                    key=f"deduct:{grant_id}",
                    ref_id=grant_id,
                )
            from app.services import attendance as attendance_svc

            await attendance_svc.mark_opened(session, grant=grant, booking=booking)
    elif result == "denied":
        if grant.status == "pending":
            grant.status = "denied"
            pay = (booking.pay_kind if booking else "") or "legacy_minutes"
            if pay in ("legacy_minutes", "minutes") and minutes > 0:
                await ledger.release_frozen(
                    session,
                    grant.user_id,
                    minutes,
                    key=f"release:{grant_id}",
                    ref_id=grant_id,
                )
    elif result == "unknown":
        # 保持冻结，标记 unknown，不自动重扣
        if grant.status == "pending":
            grant.status = "unknown"
    else:
        raise ValueError("非法回执")
    if correlation_id:
        grant.correlation_id = correlation_id
    await session.flush()
    return grant
