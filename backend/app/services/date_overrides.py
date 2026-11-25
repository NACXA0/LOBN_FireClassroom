from __future__ import annotations

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import DateOverride
from app.services.site_settings import local_dt


def day_str(ts: float) -> str:
    d = local_dt(ts)
    return f"{d.year:04d}-{d.month:02d}-{d.day:02d}"


async def get_for_day(session: AsyncSession, day: str) -> DateOverride | None:
    result = await session.exec(select(DateOverride).where(DateOverride.day == day))
    return result.first()


async def list_upcoming(session: AsyncSession, from_day: str, limit: int = 60) -> list[DateOverride]:
    result = await session.exec(
        select(DateOverride)
        .where(DateOverride.day >= from_day)
        .order_by(DateOverride.day)
        .limit(limit)
    )
    return list(result.all())


async def upsert(
    session: AsyncSession,
    *,
    day: str,
    closed_all_day: bool = True,
    open_minute_start: int = 0,
    open_minute_end: int = 1440,
    note: str = "",
) -> DateOverride:
    row = await get_for_day(session, day)
    if row is None:
        row = DateOverride(day=day)
        session.add(row)
    row.closed_all_day = closed_all_day
    row.open_minute_start = open_minute_start
    row.open_minute_end = open_minute_end
    row.note = note
    await session.commit()
    await session.refresh(row)
    return row


async def delete_day(session: AsyncSession, day: str) -> bool:
    row = await get_for_day(session, day)
    if row is None:
        return False
    await session.delete(row)
    await session.commit()
    return True


def override_public(row: DateOverride) -> dict:
    return {
        "id": row.id,
        "day": row.day,
        "closed_all_day": row.closed_all_day,
        "open_minute_start": row.open_minute_start,
        "open_minute_end": row.open_minute_end,
        "note": row.note,
    }


async def check_start_allowed(session: AsyncSession, start_ts: float) -> tuple[bool, str]:
    """返回 (ok, reason)。停约日或覆盖时段外则拒绝。"""
    day = day_str(start_ts)
    ov = await get_for_day(session, day)
    if ov is None:
        return True, ""
    if ov.closed_all_day:
        return False, f"{day} 停约（全天）"
    start_local = local_dt(start_ts)
    minute = start_local.hour * 60 + start_local.minute
    o_start = max(0, min(1440, int(ov.open_minute_start)))
    o_end = max(0, min(1440, int(ov.open_minute_end)))
    if o_start < o_end:
        if not (o_start <= minute < o_end):
            return False, f"{day} 仅开放自定义时段"
    elif o_start > o_end:
        if not (minute >= o_start or minute < o_end):
            return False, f"{day} 仅开放自定义时段"
    return True, ""
