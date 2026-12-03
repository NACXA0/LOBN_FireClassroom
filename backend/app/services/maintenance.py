from __future__ import annotations

import asyncio
import time
from pathlib import Path

from loguru import logger
from sqlmodel import col, select

from app.config import settings
from app.db import session_factory
from app.models import AdminEvent, FaceStaging, RefreshToken
from app.services import booking, booking_lifecycle, notify, outbox


async def cleanup_face_staging() -> int:
    now = time.time()
    removed = 0
    factory = session_factory()
    async with factory() as session:
        result = await session.exec(
            select(FaceStaging)
            .where(FaceStaging.status == "pending", FaceStaging.expires_at < now)
            .limit(200)
        )
        for row in list(result.all()):
            row.status = "expired"
            p = Path(row.path)
            if p.exists():
                try:
                    p.unlink()
                    removed += 1
                except OSError:
                    logger.warning("删除人脸暂存失败 path={}", row.path)

        done = await session.exec(
            select(FaceStaging)
            .where(col(FaceStaging.status).in_(["accepted", "rejected", "expired"]))
            .limit(200)
        )
        for row in list(done.all()):
            p = Path(row.path)
            if p.exists():
                try:
                    p.unlink()
                    removed += 1
                except OSError:
                    pass
            if row.created_at < now - 7 * 86400:
                await session.delete(row)
        await session.commit()
    return removed


async def cleanup_refresh_tokens() -> int:
    now = time.time()
    deleted = 0
    factory = session_factory()
    async with factory() as session:
        result = await session.exec(
            select(RefreshToken)
            .where((RefreshToken.expires_at < now) | (RefreshToken.revoked == True))  # noqa: E712
            .limit(500)
        )
        for row in list(result.all()):
            await session.delete(row)
            deleted += 1
        await session.commit()
    return deleted


async def scrub_orphan_face_files() -> int:
    folder = settings.data_path() / "face_staging"
    if not folder.exists():
        return 0
    factory = session_factory()
    async with factory() as session:
        result = await session.exec(select(FaceStaging.path))
        known = {Path(p).resolve() for p in result.all()}
    removed = 0
    for f in folder.iterdir():
        if f.is_file() and f.resolve() not in known:
            try:
                f.unlink()
                removed += 1
            except OSError:
                pass
    return removed


async def cleanup_admin_events() -> int:
    """AdminEvent 保留 90 天，分批删除。"""
    cutoff = time.time() - 90 * 86400
    deleted = 0
    factory = session_factory()
    async with factory() as session:
        result = await session.exec(
            select(AdminEvent).where(AdminEvent.ts < cutoff).limit(500)
        )
        for row in list(result.all()):
            await session.delete(row)
            deleted += 1
        if deleted:
            await session.commit()
    return deleted


async def cleanup_old_uploads(*, max_age_days: float = 180.0, max_files: int = 500) -> int:
    """清理 uploads 中过久未改动的文件，禁止无限堆积。"""
    root = settings.data_path() / "uploads"
    if not root.exists():
        return 0
    cutoff = time.time() - max(1.0, max_age_days) * 86400.0
    removed = 0
    for f in root.rglob("*"):
        if removed >= max_files:
            break
        if not f.is_file():
            continue
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
                removed += 1
        except OSError:
            pass
    return removed


async def cleanup_process_logs(*, max_bytes: int = 50 * 1024 * 1024) -> int:
    """截断/滚动 START.sh 直写的 classroom.log，避免与 loguru 并行时撑爆磁盘。"""
    log_path = settings.data_path() / "logs" / "classroom.log"
    if not log_path.exists():
        return 0
    try:
        size = log_path.stat().st_size
    except OSError:
        return 0
    if size <= max_bytes:
        return 0
    rotated = log_path.with_suffix(".log.1")
    try:
        if rotated.exists():
            rotated.unlink()
        log_path.rename(rotated)
        log_path.write_text("", encoding="utf-8")
        return 1
    except OSError:
        return 0


async def checkpoint_sqlite() -> int:
    """WAL checkpoint，降低长时间运行后的 wal 膨胀。"""
    try:
        from sqlalchemy import text

        factory = session_factory()
        async with factory() as session:
            await session.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
            await session.commit()
        return 1
    except Exception:
        logger.warning("sqlite wal_checkpoint 失败", exc_info=True)
        return 0


async def run_maintenance_once() -> None:
    try:
        a = await cleanup_face_staging()
        b = await cleanup_refresh_tokens()
        c = await scrub_orphan_face_files()
        d = await cleanup_admin_events()
        uploads_n = await cleanup_old_uploads()
        proc_log_n = await cleanup_process_logs()
        wal_n = await checkpoint_sqlite()
        factory = session_factory()
        async with factory() as session:
            from app.services import course_session as course_session_svc

            await course_session_svc.process_quorum_deadlines(session)
            life = await booking_lifecycle.advance_booking_statuses(session)
            expired = await booking.expire_pending_confirm(session)
            soon = await outbox.enqueue_class_soon(session)
            retain = await outbox.enqueue_wrong_and_weekly(session)
            flushed = await outbox.flush_queued(session)
            reminded = await notify.remind_upcoming(session)
            from app.services import marketing as marketing_svc

            calendar_n = await marketing_svc.grant_calendar_coupons(session)
            from app.services import refunds as refund_svc
            from app.services.payments import get_payment_port
            from app.models import ProductOrder, PaymentAttempt
            from app.config import settings
            import time as _time
            from sqlmodel import select as _select, col as _col

            refund_n = await refund_svc.reconcile_refunds(session)
            # 未付超时关单
            closed_n = 0
            ttl = max(60, int(settings.pay_order_ttl_sec or 1800))
            cutoff = _time.time() - ttl
            from sqlalchemy import or_ as _or

            pending = list(
                (
                    await session.exec(
                        _select(ProductOrder).where(
                            ProductOrder.status == "pending_pay",
                            _or(
                                ProductOrder.pay_status == "unpaid",
                                ProductOrder.pay_status == "paying",
                            ),
                            ProductOrder.created_at < cutoff,
                        )
                    )
                ).all()
            )
            port = get_payment_port()
            for order in pending:
                if order.wx_out_trade_no:
                    try:
                        await port.close_order(out_trade_no=order.wx_out_trade_no)
                    except Exception:
                        pass
                order.status = "cancelled"
                order.pay_status = "closed"
                order.closed_at = _time.time()
                closed_n += 1
            # 已支付未发权益补偿
            grant_n = 0
            paid_missing = list(
                (
                    await session.exec(
                        _select(ProductOrder).where(
                            ProductOrder.pay_status == "paid",
                            ProductOrder.entitlement_granted == False,  # noqa: E712
                        )
                    )
                ).all()
            )
            from app.services import shop as shop_svc

            for order in paid_missing:
                await shop_svc.mark_order_paid(session, order)
                grant_n += 1
            if closed_n or grant_n or refund_n:
                await session.commit()
        if (
            a
            or b
            or c
            or d
            or uploads_n
            or proc_log_n
            or wal_n
            or life.get("to_active")
            or life.get("to_done")
            or reminded
            or expired
            or soon
            or retain
            or flushed
            or calendar_n
        ):
            logger.info(
                "维护完成 face={} tokens={} orphans={} events={} uploads={} proclog={} wal={} life={} remind={} expire_pc={} soon={} flush={} calendar={}",
                a,
                b,
                c,
                d,
                uploads_n,
                proc_log_n,
                wal_n,
                life,
                reminded,
                expired,
                soon,
                flushed,
                calendar_n,
            )
    except Exception:
        logger.exception("维护任务失败")


async def maintenance_loop(stop: asyncio.Event) -> None:
    from app.services.ttl_cache import cache

    interval = max(60, settings.maintenance_interval_sec)
    while not stop.is_set():
        if cache.get("ops:maintenance_requested"):
            cache.delete("ops:maintenance_requested")
            await run_maintenance_once()
        else:
            await run_maintenance_once()
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except TimeoutError:
            continue
