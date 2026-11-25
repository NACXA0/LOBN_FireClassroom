from __future__ import annotations

import asyncio
import time

import httpx
from loguru import logger
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import AdminEvent, Booking, LedgerEntry
from app.services import site_settings as settings_svc
from app.services.site_settings import local_dt


async def _post_webhook(url: str, content: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.post(url, json={"msgtype": "text", "text": {"content": content}})
        return resp.status_code < 300
    except Exception:
        logger.exception("企微 webhook 失败")
        return False


async def notify_booking_event(session: AsyncSession, kind: str, booking: Booking) -> None:
    """创建/确认/取消：开关打开时异步 POST，失败写 AdminEvent。"""
    cfg = await settings_svc.get_or_create(session)
    if not cfg.wecom_notify_bookings:
        return
    url = (cfg.wecom_webhook or "").strip()
    if not url:
        session.add(
            AdminEvent(
                actor="system",
                action="wecom_skip",
                detail="开关已开但未配置 webhook",
                ref_type="booking",
                ref_id=booking.order_id,
            )
        )
        await session.commit()
        return

    start = local_dt(booking.start_ts).strftime("%Y-%m-%d %H:%M")
    content = (
        f"【{cfg.display_name}】预约{kind}\n"
        f"订单 {booking.order_id}\n"
        f"用户 {booking.user_id} · {booking.minutes} 分钟\n"
        f"开始 {start} · 状态 {booking.status}"
    )
    order_id = booking.order_id

    async def _run() -> None:
        ok = await _post_webhook(url, content)
        if not ok:
            factory = __import__("app.db", fromlist=["session_factory"]).session_factory()
            async with factory() as s:
                s.add(
                    AdminEvent(
                        actor="system",
                        action="wecom_fail",
                        detail=f"{kind} 推送失败",
                        ref_type="booking",
                        ref_id=order_id,
                    )
                )
                await s.commit()

    asyncio.create_task(_run())


async def remind_upcoming(session: AsyncSession) -> int:
    """按 notify_before_minutes 扫描即将开始的 booked/active，幂等键 remind:{order_id}。"""
    cfg = await settings_svc.get_or_create(session)
    if not cfg.wecom_notify_bookings:
        return 0
    url = (cfg.wecom_webhook or "").strip()
    if not url:
        return 0
    before = max(0, int(cfg.notify_before_minutes)) * 60
    now = time.time()
    window_end = now + before
    result = await session.exec(
        select(Booking).where(
            col(Booking.status).in_(["booked", "active"]),
            Booking.start_ts >= now,
            Booking.start_ts <= window_end,
        )
    )
    sent = 0
    for booking in result.all():
        key = f"remind:{booking.order_id}"
        exists = await session.exec(select(LedgerEntry).where(LedgerEntry.idempotency_key == key))
        if exists.first():
            continue
        # 用 LedgerEntry 作幂等占位（delta=0），避免重复提醒
        session.add(
            LedgerEntry(
                user_id=booking.user_id,
                delta=0,
                kind="remind",
                ref_type="booking",
                ref_id=booking.order_id,
                idempotency_key=key,
            )
        )
        await session.commit()
        start = local_dt(booking.start_ts).strftime("%Y-%m-%d %H:%M")
        content = (
            f"【{cfg.display_name}】开课提醒\n"
            f"订单 {booking.order_id}\n"
            f"将于 {start} 开始（提前 {cfg.notify_before_minutes} 分钟）"
        )
        ok = await _post_webhook(url, content)
        if not ok:
            session.add(
                AdminEvent(
                    actor="system",
                    action="wecom_fail",
                    detail="开课提醒推送失败",
                    ref_type="booking",
                    ref_id=booking.order_id,
                )
            )
            await session.commit()
        else:
            sent += 1
    return sent
