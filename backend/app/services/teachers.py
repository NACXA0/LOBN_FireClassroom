from __future__ import annotations

import time
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Booking, Teacher, TeacherPresence, TeacherShift
from app.services import site_settings as settings_svc
from app.services.site_settings import TZ, local_dt

_OCCUPY_STATUSES = ("booked", "active", "pending_confirm")


def chat_availability(t: Teacher) -> tuple[bool, str]:
    """学员能否发起师生聊天；关闭时返回可读原因（勿用「暂无」）。"""
    status = getattr(t, "status", "") or "active"
    enabled = bool(getattr(t, "enabled", True))
    if enabled and status == "active":
        return True, ""
    if status == "invited":
        return False, "教师资料未完善，暂未开放聊天"
    if not enabled or status == "disabled":
        return False, "教师已停用，暂未开放聊天"
    return False, "暂未开放聊天"


def teacher_public(t: Teacher) -> dict:
    open_chat, reason = chat_availability(t)
    return {
        "id": t.id,
        "name": t.name,
        "title": t.title,
        "avatar_url": t.avatar_url,
        "kind": t.kind,
        "bio": t.bio,
        "phone": getattr(t, "phone", "") or "",
        "subjects": getattr(t, "subjects", "") or "",
        "grade": getattr(t, "grade", "") or "讲师",
        "status": getattr(t, "status", "") or "active",
        "featured": bool(t.featured),
        "chat_open": open_chat,
        "chat_disabled_reason": reason,
    }


async def overlapping_shifts(
    session: AsyncSession,
    room_id: int,
    start_ts: float,
    end_ts: float,
) -> list[TeacherShift]:
    result = await session.exec(
        select(TeacherShift)
        .where(
            TeacherShift.room_id == room_id,
            TeacherShift.start_ts < end_ts,
            TeacherShift.end_ts > start_ts,
        )
        .order_by(TeacherShift.id)
    )
    return list(result.all())


async def count_shift_occupancy(
    session: AsyncSession,
    room_id: int,
    shift_start: float,
    shift_end: float,
) -> int:
    from sqlmodel import func

    result = await session.exec(
        select(func.count())
        .select_from(Booking)
        .where(
            Booking.room_id == room_id,
            col(Booking.status).in_(list(_OCCUPY_STATUSES)),
            Booking.start_ts < shift_end,
            Booking.end_ts > shift_start,
        )
    )
    return int(result.one() or 0)


async def occupancy_by_shifts(
    session: AsyncSession,
    shifts: list[TeacherShift],
) -> dict[int, int]:
    """一条查询算出多班次已约人数；无重叠班次返回空 dict。"""
    from sqlmodel import func

    if not shifts:
        return {}
    room_ids = {int(s.room_id) for s in shifts}
    min_start = min(float(s.start_ts) for s in shifts)
    max_end = max(float(s.end_ts) for s in shifts)
    rows = list(
        (
            await session.exec(
                select(Booking).where(
                    col(Booking.room_id).in_(list(room_ids)),
                    col(Booking.status).in_(list(_OCCUPY_STATUSES)),
                    Booking.start_ts < max_end,
                    Booking.end_ts > min_start,
                )
            )
        ).all()
    )
    out: dict[int, int] = {int(s.id): 0 for s in shifts if s.id is not None}
    for s in shifts:
        if s.id is None:
            continue
        n = 0
        for b in rows:
            if int(b.room_id) != int(s.room_id):
                continue
            if b.start_ts < s.end_ts and b.end_ts > s.start_ts:
                n += 1
        out[int(s.id)] = n
    return out


async def assert_shift_capacity(
    session: AsyncSession,
    room_id: int,
    start_ts: float,
    end_ts: float,
) -> list[TeacherShift]:
    """在写锁内调用：重叠排班满员则 409。返回重叠排班列表（可能为空）。"""
    shifts = await overlapping_shifts(session, room_id, start_ts, end_ts)
    for shift in shifts:
        cap = max(1, int(shift.capacity or 1))
        used = await count_shift_occupancy(session, room_id, shift.start_ts, shift.end_ts)
        if used >= cap:
            raise HTTPException(409, "本场已满")
    return shifts


async def set_presence(
    session: AsyncSession,
    teacher_id: int,
    on_site: bool,
) -> TeacherPresence:
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None or not teacher.enabled:
        raise HTTPException(404, "老师不存在")
    row = await session.get(TeacherPresence, teacher_id)
    now = time.time()
    if row is None:
        row = TeacherPresence(teacher_id=teacher_id, school_id=teacher.school_id)
        session.add(row)
    row.on_site = bool(on_site)
    row.since_ts = now if on_site else 0.0
    await session.commit()
    await session.refresh(row)
    return row


def _shift_item(
    shift: TeacherShift,
    teacher: Teacher | None,
    booked: int,
    now: float,
) -> dict:
    cap = max(1, int(shift.capacity or 1))
    remaining = max(0, cap - booked)
    return {
        "shift_id": shift.id,
        "teacher_id": shift.teacher_id,
        "teacher_name": teacher.name if teacher else "",
        "title": teacher.title if teacher else "",
        "avatar_url": teacher.avatar_url if teacher else "",
        "kind": teacher.kind if teacher else "resident",
        "room_id": shift.room_id,
        "start_ts": shift.start_ts,
        "end_ts": shift.end_ts,
        "capacity": cap,
        "booked": booked,
        "remaining": remaining,
        "starts_in_sec": max(0, int(shift.start_ts - now)),
        "full": remaining <= 0,
    }


async def board(session: AsyncSession, *, store_id: int | None = None) -> dict:
    from app.services import stores as stores_svc

    now = time.time()
    server_ts_ms = int(now * 1000)
    day0, day1 = settings_svc.shanghai_day_bounds(now)
    store = await stores_svc.get_store(session, store_id)
    sid = store.id or 1
    room_id = store.room_id

    teachers = {
        t.id: t
        for t in (
            await session.exec(
                select(Teacher).where(
                    Teacher.enabled == True,  # noqa: E712
                    Teacher.school_id == sid,
                )
            )
        ).all()
        if t.id is not None
    }
    # 兼容未分校老师 school_id=1 且当前也是 1
    if not teachers and sid == 1:
        teachers = {
            t.id: t
            for t in (
                await session.exec(select(Teacher).where(Teacher.enabled == True))  # noqa: E712
            ).all()
            if t.id is not None
        }

    presence_rows = (
        await session.exec(
            select(TeacherPresence).where(
                TeacherPresence.on_site == True,  # noqa: E712
                TeacherPresence.school_id == sid,
            )
        )
    ).all()
    on_site = []
    for p in presence_rows:
        t = teachers.get(p.teacher_id)
        if not t:
            continue
        on_site.append(
            {
                **teacher_public(t),
                "since_ts": p.since_ts,
            }
        )

    today_shifts = (
        await session.exec(
            select(TeacherShift)
            .where(
                TeacherShift.start_ts < day1,
                TeacherShift.end_ts > day0,
                TeacherShift.room_id == room_id,
            )
            .order_by(TeacherShift.start_ts)
        )
    ).all()

    occ = await occupancy_by_shifts(session, list(today_shifts))
    today = []
    for s in today_shifts:
        t = teachers.get(s.teacher_id)
        if t is None:
            continue
        booked = occ.get(int(s.id or 0), 0)
        today.append(_shift_item(s, t, booked, now))

    next_item = None
    upcoming = (
        await session.exec(
            select(TeacherShift)
            .where(TeacherShift.start_ts > now, TeacherShift.room_id == room_id)
            .order_by(TeacherShift.start_ts)
            .limit(20)
        )
    ).all()
    occ_up = await occupancy_by_shifts(session, list(upcoming[:5]))
    for s in upcoming:
        t = teachers.get(s.teacher_id)
        if t is None:
            continue
        booked = occ_up.get(int(s.id or 0), 0)
        next_item = _shift_item(s, t, booked, now)
        break

    featured_list = sorted(
        [t for t in teachers.values() if t.featured],
        key=lambda x: (0 if x.kind == "resident" else 1, x.id or 0),
    )
    featured = [teacher_public(t) for t in featured_list]

    return {
        "server_ts": server_ts_ms,
        "store_id": sid,
        "on_site": on_site,
        "next": next_item,
        "today": today,
        "featured": featured,
        "emergency_phone": store.emergency_phone or "",
        "timezone": "Asia/Shanghai",
    }


async def week_board(
    session: AsyncSession, from_ts: float | None = None, *, store_id: int | None = None
) -> dict:
    from app.services import stores as stores_svc

    now = time.time()
    base = from_ts if from_ts is not None else now
    dt = local_dt(base)
    day0 = datetime(dt.year, dt.month, dt.day, tzinfo=TZ)
    start = day0.timestamp()
    end = (day0 + timedelta(days=7)).timestamp()
    store = await stores_svc.get_store(session, store_id)
    sid = store.id or 1
    room_id = store.room_id

    teachers = {
        t.id: t
        for t in (
            await session.exec(
                select(Teacher).where(
                    Teacher.enabled == True,  # noqa: E712
                    Teacher.school_id == sid,
                )
            )
        ).all()
        if t.id is not None
    }
    if not teachers and sid == 1:
        teachers = {
            t.id: t
            for t in (
                await session.exec(select(Teacher).where(Teacher.enabled == True))  # noqa: E712
            ).all()
            if t.id is not None
        }
    shifts = (
        await session.exec(
            select(TeacherShift)
            .where(
                TeacherShift.start_ts < end,
                TeacherShift.end_ts > start,
                TeacherShift.room_id == room_id,
            )
            .order_by(TeacherShift.start_ts)
        )
    ).all()

    occ = await occupancy_by_shifts(session, list(shifts))
    days: dict[str, list] = {}
    for s in shifts:
        t = teachers.get(s.teacher_id)
        if t is None:
            continue
        key = local_dt(s.start_ts).strftime("%Y-%m-%d")
        booked = occ.get(int(s.id or 0), 0)
        days.setdefault(key, []).append(_shift_item(s, t, booked, now))

    out_days = [{"day": k, "shifts": days[k]} for k in sorted(days.keys())]
    return {
        "server_ts": int(now * 1000),
        "store_id": sid,
        "from": day0.strftime("%Y-%m-%d"),
        "days": out_days,
    }
