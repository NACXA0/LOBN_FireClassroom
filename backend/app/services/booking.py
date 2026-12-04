from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Booking, Grant, Room, SiteSettings
from app.services import date_overrides, entitlement as entitlement_svc, ledger, site_settings as settings_svc
from app.services import outbox as outbox_svc
from app.services import teachers as teachers_svc
from app.services.grants import create_grant_for_booking
from app.services.site_settings import TZ, local_dt, parse_durations, weekday_open
from app.services import notify as notify_svc

# 同进程并发：写锁外 COUNT 会超卖；配合 BEGIN IMMEDIATE
_capacity_lock = asyncio.Lock()


async def _begin_immediate(session: AsyncSession) -> None:
    """拿到 SQLite RESERVED 锁后再做容量 COUNT。"""
    if session.in_transaction():
        await session.rollback()
    conn = await session.connection()
    await conn.exec_driver_sql("BEGIN IMMEDIATE")


async def create_booking(
    session: AsyncSession,
    user_id: int,
    room_id: int,
    start_ts: float,
    end_ts: float,
    *,
    accepted_subscribe_keys: list[str] | None = None,
) -> Booking:
    # 产品：生产环境学员自助教室预约已下线，改约课 / 客服谈妥后由店员写 Grant。
    # 开发/单测仍走完整预约链路，覆盖重叠、门禁队列与结算回归。
    from app.config import settings as app_settings

    if app_settings.is_prod:
        raise HTTPException(410, "请改用约课或联系客服到店")
    if end_ts <= start_ts:
        raise HTTPException(400, "结束时间必须晚于开始时间")

    # 先确保站点配置存在，避免写锁内 get_or_create 提前 commit
    await settings_svc.get_or_create(session)

    async with _capacity_lock:
        await _begin_immediate(session)

        room = await session.get(Room, room_id)
        if room is None or not room.enabled:
            raise HTTPException(404, "教室不存在")

        cfg = await session.get(SiteSettings, 1)
        if cfg is None:
            raise HTTPException(500, "站点配置缺失")
        now = time.time()
        minutes = max(1, int((end_ts - start_ts) / 60))
        await _validate_booking_rules(session, cfg, room_id, start_ts, end_ts, minutes, now)

        shifts = await teachers_svc.assert_shift_capacity(session, room_id, start_ts, end_ts)
        if not shifts:
            # 无老师排班：保持原「教室单预约」互斥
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
        from app.services.stores import store_id_for_room

        store_id = await store_id_for_room(session, room_id)
        # 新路径：扣订阅/次卡权益，不再冻结分钟
        ent, visit = await entitlement_svc.consume_for_booking(
            session, user_id=user_id, cfg=cfg, store_id=store_id
        )
        booking = Booking(
            user_id=user_id,
            room_id=room_id,
            start_ts=start_ts,
            end_ts=end_ts,
            status="pending_confirm" if cfg.booking_requires_confirm else "booked",
            order_id=order_id,
            minutes=minutes,
            pay_kind="entitlement",
            entitlement_id=ent.id,
            visit_window_id=visit.id if visit else None,
        )
        session.add(booking)
        await session.flush()
        if visit:
            visit.booking_id = booking.id
        if not cfg.booking_requires_confirm:
            await create_grant_for_booking(session, booking)
        await session.commit()
        await session.refresh(booking)

    await notify_svc.notify_booking_event(session, "created", booking)
    await outbox_svc.enqueue_booking_confirm(
        session, booking, accepted_keys=accepted_subscribe_keys
    )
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
    ok_ov, reason_ov = await date_overrides.check_start_allowed(session, start_ts)
    if not ok_ov:
        raise HTTPException(400, reason_ov)

    ov = await date_overrides.get_for_day(session, date_overrides.day_str(start_ts))
    if ov is None or not ov.closed_all_day:
        if not weekday_open(cfg, start_ts) and ov is None:
            raise HTTPException(400, "该日教室未开放预约")

    start_local = local_dt(start_ts)
    start_minute = start_local.hour * 60 + start_local.minute
    if ov and not ov.closed_all_day:
        o_start = max(0, min(1440, int(ov.open_minute_start)))
        o_end = max(0, min(1440, int(ov.open_minute_end)))
    else:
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
    await notify_svc.notify_booking_event(session, "confirmed", booking)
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
    # 旧分钟单仍释放冻结；权益单在未开门时退次
    pay = booking.pay_kind or "legacy_minutes"
    if pay in ("legacy_minutes", "minutes"):
        await ledger.release_frozen(
            session,
            booking.user_id,
            booking.minutes,
            key=f"cancel_release:{booking.order_id}",
            ref_id=booking.order_id,
        )
    else:
        opened = await session.exec(
            select(Grant).where(
                Grant.order_id == booking.order_id,
                Grant.status == "opened",
            )
        )
        if opened.first() is None:
            await entitlement_svc.refund_session_visit(
                session,
                entitlement_id=booking.entitlement_id,
                visit_window_id=booking.visit_window_id,
            )
    grants = await session.exec(
        select(Grant).where(Grant.order_id == booking.order_id, Grant.status == "pending")
    )
    for g in grants.all():
        g.status = "denied"
    await session.commit()
    await session.refresh(booking)
    await notify_svc.notify_booking_event(session, "cancelled", booking)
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


async def expire_pending_confirm(session: AsyncSession) -> int:
    """pending_confirm 超过 TTL 自动取消并释放席位。"""
    cfg = await settings_svc.get_or_create(session)
    ttl = max(60, int(cfg.pending_confirm_ttl_sec or 900))
    cutoff = time.time() - ttl
    result = await session.exec(
        select(Booking).where(
            Booking.status == "pending_confirm",
            Booking.created_at < cutoff,
        ).limit(100)
    )
    n = 0
    for booking in list(result.all()):
        try:
            await _cancel_booking_row(session, booking, enforce_notice=False)
            n += 1
        except HTTPException:
            continue
    return n
