"""教室 / 教师时间冲突：约课与甘特图共用。"""

from __future__ import annotations

from fastapi import HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import CourseSession, TeacherShift


ACTIVE_SESSION = ("pending", "open", "confirmed")


async def assert_room_free(
    session: AsyncSession,
    *,
    room_id: int,
    start_ts: float,
    end_ts: float,
    exclude_session_id: int | None = None,
    exclude_shift_id: int | None = None,
) -> None:
    if end_ts <= start_ts:
        raise HTTPException(400, "结束时间必须晚于开始时间")
    q = select(CourseSession).where(
        CourseSession.room_id == room_id,
        col(CourseSession.status).in_(list(ACTIVE_SESSION)),
        CourseSession.start_ts < end_ts,
        CourseSession.end_ts > start_ts,
    )
    if exclude_session_id:
        q = q.where(CourseSession.id != exclude_session_id)
    if (await session.exec(q)).first():
        raise HTTPException(409, "教室此时段已有约课")

    sq = select(TeacherShift).where(
        TeacherShift.room_id == room_id,
        TeacherShift.start_ts < end_ts,
        TeacherShift.end_ts > start_ts,
    )
    if exclude_shift_id:
        sq = sq.where(TeacherShift.id != exclude_shift_id)
    # 值班可与约课同店并存：仅当约课独占教室时冲突由课次侧检查；
    # 这里不把值班当教室占用（值班表示可叠人接待）。


async def assert_teacher_free(
    session: AsyncSession,
    *,
    teacher_id: int,
    start_ts: float,
    end_ts: float,
    exclude_session_id: int | None = None,
    exclude_shift_id: int | None = None,
) -> None:
    if end_ts <= start_ts:
        raise HTTPException(400, "结束时间必须晚于开始时间")
    q = select(CourseSession).where(
        CourseSession.teacher_id == teacher_id,
        col(CourseSession.status).in_(list(ACTIVE_SESSION)),
        CourseSession.start_ts < end_ts,
        CourseSession.end_ts > start_ts,
    )
    if exclude_session_id:
        q = q.where(CourseSession.id != exclude_session_id)
    if (await session.exec(q)).first():
        raise HTTPException(409, "教师此时段已有约课")

    sq = select(TeacherShift).where(
        TeacherShift.teacher_id == teacher_id,
        TeacherShift.start_ts < end_ts,
        TeacherShift.end_ts > start_ts,
    )
    if exclude_shift_id:
        sq = sq.where(TeacherShift.id != exclude_shift_id)
    if (await session.exec(sq)).first():
        raise HTTPException(409, "教师此时段已有值班")


async def assert_slot_free(
    session: AsyncSession,
    *,
    teacher_id: int,
    room_id: int,
    start_ts: float,
    end_ts: float,
    exclude_session_id: int | None = None,
) -> None:
    await assert_room_free(
        session,
        room_id=room_id,
        start_ts=start_ts,
        end_ts=end_ts,
        exclude_session_id=exclude_session_id,
    )
    await assert_teacher_free(
        session,
        teacher_id=teacher_id,
        start_ts=start_ts,
        end_ts=end_ts,
        exclude_session_id=exclude_session_id,
    )
