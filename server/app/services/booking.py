from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Booking, Grant, Room
from app.services import ledger, site_settings as settings_svc
from app.services.grants import create_grant_for_booking
from app.services.site_settings import TZ, local_dt, parse_durations, weekday_open


async def create_booking(
    session: AsyncSession,
    user_id: int,
    room_id: int,
    start_ts: float,
    end_ts: float,
) -> Booking:
    if end_ts <= start_ts:
        raise HTTPException(400, "结束时间必须晚于开始时间")
    room = await session.get(Room, room_id)
    if room is None or not room.enabled:
        raise HTTPException(404, "教室不存在")

    cfg = await settings_svc.get_or_create(session)
    now = time.time()
    minutes = max(1, int((end_ts - start_ts) / 60))
    await _validate_booking_rules(session, cfg, room_id, start_ts, end_ts, minutes, now)

    overlap = await session.exec(
        select(Booking).where(
            Booking.room_id == room_id,
            col(Booking.status).in_(["pending_pay", "booked", "active", "pending_confirm"]),
            Booking.start_ts < end_ts + cfg.buffer_minutes * 60,
            Booking.end_ts > start_ts - cfg.buffer_minutes * 60,
        )
    )
    if overlap.first():
        raise HTTPException(409, "该教室时段已被预约（含缓冲）")

    order_id = f"o_{uuid.uuid4().hex[:12]}"
    initial = "pending_confirm" if cfg.booking_requires_confirm else "pending_pay"
    booking = Booking(
        user_id=user_id,
        room_id=room_id,
        start_ts=start_ts,
        end_ts=end_ts,
        status=initial,
        order_id=order_id,
        minutes=minutes,
    )
    session.add(booking)
    await session.flush()
    await ledger.freeze(
        session,
        user_id,
        minutes,
        key=f"freeze:{order_id}",
        ref_type="booking",
        ref_id=order_id,
    )
    if cfg.booking_requires_confirm:
        booking.status = "pending_confirm"
    else:
        booking.status = "booked"
        await create_grant_for_booking(session, booking)
    await session.commit()
    await session.refresh(booking)
    return booking


async def _validate_booking_rules(
    session: AsyncSession,
    cfg,
    room_id: int,
    start_ts: float,
    end_ts: float,
    minutes: int,
    now: float,
) -> None:
    if not weekday_open(cfg, start_ts):
        raise HTTPException(400, "该日教室未开放预约")

    # 开放时段：预约开始时刻需落在当日开放分钟内
    start_local = local_dt(start_ts)
    start_minute = start_local.hour * 60 + start_local.minute
    o_start = max(0, min(1440, int(cfg.open_minute_start)))
    o_end = max(0, min(1440, int(cfg.open_minute_end)))
    if not (o_start == 0 and o_end >= 1440):
        if o_start < o_end:
            if not (o_start <= start_minute < o_end):
                raise HTTPException(400, "开始时间不在开放时段内")
        elif o_start > o_end:
            if not (start_minute >= o_start or start_minute < o_end):
                raise HTTPException(400, "开始时间不在开放时段内")

    notice = max(0, int(cfg.min_notice_minutes)) * 60
    if start_ts < now + notice:
        raise HTTPException(400, f"需至少提前 {cfg.min_notice_minutes} 分钟预约")

    max_adv = max(1, int(cfg.max_advance_days))
    if start_ts > now + max_adv * 86400:
        raise HTTPException(400, f"最多可提前 {max_adv} 天预约")

    slot = max(1, int(cfg.slot_minutes))
    if minutes % slot != 0:
        raise HTTPException(400, f"时长须为 {slot} 分钟的整数倍")

    allowed = parse_durations(cfg)
    if minutes not in allowed:
        raise HTTPException(400, f"可选时长：{', '.join(str(x) for x in allowed)} 分钟")

    # 对齐到 slot：开始时间按本地对齐
    if (start_local.minute % slot) != 0 or start_local.second != 0:
        # 允许整秒偏差 <1s
        if start_local.second > 1 or (start_local.minute % slot) != 0:
            raise HTTPException(400, f"开始时间须按 {slot} 分钟对齐")

    day_cap = int(cfg.max_bookings_per_day or 0)
    if day_cap > 0:
        day0 = datetime(start_local.year, start_local.month, start_local.day, tzinfo=TZ)
        day1 = day0 + timedelta(days=1)
        count = (
            await session.exec(
                select(Booking).where(
                    Booking.room_id == room_id,
                    col(Booking.status).in_(["pending_pay", "booked", "active", "pending_confirm"]),
                    Booking.start_ts >= day0.timestamp(),
                    Booking.start_ts < day1.timestamp(),
                )
            )
        ).all()
        if len(count) >= day_cap:
            raise HTTPException(409, f"当日预约已满（上限 {day_cap}）")


async def confirm_booking_staff(session: AsyncSession, booking_id: int) -> Booking:
    booking = await session.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(404, "预约不存在")
    if booking.status != "pending_confirm":
        raise HTTPException(400, "当前状态无需确认")
    booking.status = "booked"
    await create_grant_for_booking(session, booking)
    await session.commit()
    await session.refresh(booking)
    return booking


async def _cancel_booking_row(session: AsyncSession, booking: Booking, *, enforce_notice: bool) -> Booking:
    if booking.status not in ("pending_pay", "booked", "pending_confirm"):
        raise HTTPException(400, "当前状态不可取消")
    if enforce_notice and booking.status == "booked":
        cfg = await settings_svc.get_or_create(session)
        notice = max(0, int(cfg.cancel_min_notice_minutes)) * 60
        if booking.start_ts - time.time() < notice:
            raise HTTPException(400, f"开始前 {cfg.cancel_min_notice_minutes} 分钟内不可取消")
    booking.status = "cancelled"
    await ledger.release_frozen(
        session,
        booking.user_id,
        booking.minutes,
        key=f"cancel_release:{booking.order_id}",
        ref_id=booking.order_id,
    )
    grants = await session.exec(
        select(Grant).where(Grant.order_id == booking.order_id, Grant.status == "pending")
    )
    for g in grants.all():
        g.status = "denied"
    await session.commit()
    await session.refresh(booking)
    return booking


async def cancel_booking(session: AsyncSession, user_id: int, booking_id: int) -> Booking:
    booking = await session.get(Booking, booking_id)
    if booking is None or booking.user_id != user_id:
        raise HTTPException(404, "预约不存在")
    return await _cancel_booking_row(session, booking, enforce_notice=True)


async def cancel_booking_staff(session: AsyncSession, booking_id: int) -> Booking:
    booking = await session.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(404, "预约不存在")
    return await _cancel_booking_row(session, booking, enforce_notice=False)
