from __future__ import annotations

import time

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Attendance, Booking, Grant, PointAccount, PointEntry, User
from app.services import site_settings as settings_svc
from app.services.site_settings import shanghai_week_bounds


async def mark_opened(
    session: AsyncSession, *, grant: Grant, booking: Booking | None
) -> Attendance | None:
    """grant 首次 opened 时记下到场开始。"""
    if booking is None or booking.id is None:
        return None
    existing = await session.exec(
        select(Attendance).where(Attendance.booking_id == booking.id)
    )
    row = existing.first()
    if row:
        return row
    row = Attendance(
        user_id=grant.user_id,
        booking_id=booking.id,
        grant_id=grant.grant_id,
        started_at=time.time(),
    )
    session.add(row)
    await session.flush()
    return row


async def settle_booking(session: AsyncSession, booking: Booking) -> Attendance | None:
    """预约 done 时结算分钟；未开门记 0 且不进排行。"""
    if booking.id is None:
        return None
    result = await session.exec(
        select(Attendance).where(Attendance.booking_id == booking.id)
    )
    row = result.first()
    if row is None:
        return None
    if row.settled:
        return row
    if not row.started_at:
        row.minutes = 0
        row.settled = True
        row.ended_at = booking.end_ts
        await session.flush()
        return row

    raw = max(0, int((booking.end_ts - row.started_at) / 60))
    row.minutes = min(max(0, booking.minutes), raw)
    row.ended_at = booking.end_ts
    row.settled = True
    await session.flush()

    if row.minutes > 0:
        await _award_points(session, row)
    return row


async def _award_points(session: AsyncSession, att: Attendance) -> None:
    cfg = await settings_svc.get_or_create(session)
    if not cfg.points_enabled:
        return
    per_hour = max(0, int(cfg.points_per_hour or 0))
    points = (att.minutes // 60) * per_hour
    if points <= 0:
        return
    key = f"attend:{att.booking_id}"
    exists = await session.exec(select(PointEntry).where(PointEntry.idempotency_key == key))
    if exists.first():
        return
    acc = await session.get(PointAccount, att.user_id)
    if acc is None:
        acc = PointAccount(user_id=att.user_id, balance=0)
        session.add(acc)
        await session.flush()
    acc.balance += points
    session.add(
        PointEntry(
            user_id=att.user_id,
            delta=points,
            minutes=att.minutes,
            booking_id=att.booking_id,
            idempotency_key=key,
        )
    )
    await session.flush()


def mask_nickname(name: str) -> str:
    n = (name or "同学").strip() or "同学"
    if len(n) == 1:
        return n + "*"
    return n[0] + "*" * min(2, len(n) - 1)


async def rank_week(session: AsyncSession, *, me_id: int | None = None) -> dict:
    cfg = await settings_svc.get_or_create(session)
    if not cfg.rank_enabled:
        return {"enabled": False, "items": [], "me": None}
    start, end = shanghai_week_bounds()
    rows = list(
        (
            await session.exec(
                select(Attendance).where(
                    Attendance.settled == True,  # noqa: E712
                    Attendance.minutes > 0,
                    Attendance.ended_at >= start,
                    Attendance.ended_at < end,
                )
            )
        ).all()
    )
    totals: dict[int, dict] = {}
    for a in rows:
        slot = totals.setdefault(a.user_id, {"minutes": 0, "first_reach": a.ended_at or a.created_at})
        slot["minutes"] += a.minutes
        slot["first_reach"] = min(slot["first_reach"], a.ended_at or a.created_at)

    ranked = sorted(
        totals.items(),
        key=lambda kv: (-kv[1]["minutes"], kv[1]["first_reach"]),
    )
    items = []
    me = None
    for i, (uid, info) in enumerate(ranked, start=1):
        user = await session.get(User, uid)
        entry = {
            "rank": i,
            "user_id": uid,
            "nickname": mask_nickname(user.nickname if user else ""),
            "minutes": info["minutes"],
            "is_me": bool(me_id and uid == me_id),
        }
        if i <= 20:
            items.append(entry)
        if me_id and uid == me_id:
            me = entry
    return {"enabled": True, "items": items, "me": me}


async def points_me(session: AsyncSession, user_id: int) -> dict:
    cfg = await settings_svc.get_or_create(session)
    if not cfg.points_enabled:
        return {"enabled": False, "balance": 0, "items": []}
    acc = await session.get(PointAccount, user_id)
    entries = list(
        (
            await session.exec(
                select(PointEntry)
                .where(PointEntry.user_id == user_id)
                .order_by(col(PointEntry.id).desc())
                .limit(50)
            )
        ).all()
    )
    return {
        "enabled": True,
        "balance": acc.balance if acc else 0,
        "items": [
            {
                "id": e.id,
                "delta": e.delta,
                "minutes": e.minutes,
                "booking_id": e.booking_id,
                "created_at": e.created_at,
            }
            for e in entries
        ],
    }
