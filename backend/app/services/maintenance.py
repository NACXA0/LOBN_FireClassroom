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


async def run_maintenance_once() -> None:
    try:
        a = await cleanup_face_staging()
        b = await cleanup_refresh_tokens()
        c = await scrub_orphan_face_files()
        d = await cleanup_admin_events()
        factory = session_factory()
        async with factory() as session:
            life = await booking_lifecycle.advance_booking_statuses(session)
            expired = await booking.expire_pending_confirm(session)
            soon = await outbox.enqueue_class_soon(session)
            retain = await outbox.enqueue_wrong_and_weekly(session)
            flushed = await outbox.flush_queued(session)
            reminded = await notify.remind_upcoming(session)
        if (
            a
            or b
            or c
            or d
            or life.get("to_active")
            or life.get("to_done")
            or reminded
            or expired
            or soon
            or retain
            or flushed
        ):
            logger.info(
                "维护完成 face={} tokens={} orphans={} events={} life={} remind={} expire_pc={} soon={} flush={}",
                a,
                b,
                c,
                d,
                life,
                reminded,
                expired,
                soon,
                flushed,
            )
    except Exception:
        logger.exception("维护任务失败")


async def maintenance_loop(stop: asyncio.Event) -> None:
    interval = max(60, settings.maintenance_interval_sec)
    while not stop.is_set():
        await run_maintenance_once()
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except TimeoutError:
            continue
