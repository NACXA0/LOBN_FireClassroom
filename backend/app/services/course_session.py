"""约课：申请、确认、报名、成团。"""

from __future__ import annotations

import time

from fastapi import HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import CourseEnrollment, CourseSession, Store, Teacher
from app.services import entitlement as entitlement_svc
from app.services import schedule_conflict
from app.services import site_settings as settings_svc
from app.services import teacher_bind
from app.services.stores import get_store_room


async def create_pending(
    session: AsyncSession,
    *,
    teacher_id: int,
    store_id: int,
    start_ts: float,
    end_ts: float,
    mode: str,
    capacity: int,
    min_enroll: int,
    quorum_deadline_ts: float,
    title: str = "",
) -> CourseSession:
    teacher = await session.get(Teacher, teacher_id)
    if not teacher or teacher.status != "active" or not teacher.enabled:
        raise HTTPException(403, "教师未激活")
    await teacher_bind.ensure_bound(session, teacher_id, store_id)
    store, room = await get_store_room(session, store_id)
    if mode not in ("quorum", "scheduled"):
        raise HTTPException(400, "开课方式无效")
    if mode == "quorum":
        if quorum_deadline_ts <= 0 or quorum_deadline_ts > start_ts:
            raise HTTPException(400, "请填写成团截止时间")
        if min_enroll < 1:
            raise HTTPException(400, "最少人数无效")
    await schedule_conflict.assert_slot_free(
        session, teacher_id=teacher_id, room_id=int(room.id or 0), start_ts=start_ts, end_ts=end_ts
    )
    row = CourseSession(
        teacher_id=teacher_id,
        store_id=int(store.id or store_id),
        room_id=int(room.id or 0),
        start_ts=start_ts,
        end_ts=end_ts,
        mode=mode,
        capacity=max(1, int(capacity or 12)),
        min_enroll=max(1, int(min_enroll or 1)) if mode == "quorum" else 1,
        quorum_deadline_ts=float(quorum_deadline_ts or 0) if mode == "quorum" else 0.0,
        status="pending",
        title=(title or "").strip()[:80],
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def manager_confirm(
    session: AsyncSession, *, session_id: int, free_visit: bool = False
) -> CourseSession:
    row = await session.get(CourseSession, session_id)
    if not row or row.status != "pending":
        raise HTTPException(404, "约课不存在或不可确认")
    await schedule_conflict.assert_slot_free(
        session,
        teacher_id=row.teacher_id,
        room_id=row.room_id,
        start_ts=row.start_ts,
        end_ts=row.end_ts,
        exclude_session_id=row.id,
    )
    row.free_visit = bool(free_visit)
    row.status = "open"
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def cancel_session(
    session: AsyncSession, *, session_id: int, by_teacher: bool = False
) -> CourseSession:
    row = await session.get(CourseSession, session_id)
    if not row:
        raise HTTPException(404, "约课不存在")
    if row.status in ("cancelled", "done"):
        return row
    if by_teacher and row.status == "open":
        enrolled = (
            await session.exec(
                select(CourseEnrollment).where(
                    CourseEnrollment.session_id == row.id,
                    CourseEnrollment.status == "enrolled",
                )
            )
        ).all()
        if enrolled:
            raise HTTPException(409, "已有报名，请联系店长取消")
    row.status = "cancelled"
    session.add(row)
    # 退还报名次数
    enrolls = (
        await session.exec(
            select(CourseEnrollment).where(
                CourseEnrollment.session_id == row.id,
                CourseEnrollment.status == "enrolled",
            )
        )
    ).all()
    for e in enrolls:
        if e.entitlement_id and not e.free_visit:
            await entitlement_svc.refund_session_visit(
                session, entitlement_id=e.entitlement_id, visit_window_id=None
            )
        e.status = "cancelled"
        session.add(e)
    await session.commit()
    await session.refresh(row)
    return row


async def enroll(
    session: AsyncSession, *, session_id: int, user_id: int
) -> CourseEnrollment:
    row = await session.get(CourseSession, session_id)
    if not row or row.status != "open":
        raise HTTPException(404, "约课未开放报名")
    if time.time() >= row.start_ts:
        raise HTTPException(409, "已开课")
    existing = (
        await session.exec(
            select(CourseEnrollment).where(
                CourseEnrollment.session_id == session_id,
                CourseEnrollment.user_id == user_id,
                CourseEnrollment.status == "enrolled",
            )
        )
    ).first()
    if existing:
        raise HTTPException(409, "已报名")
    count = len(
        (
            await session.exec(
                select(CourseEnrollment).where(
                    CourseEnrollment.session_id == session_id,
                    CourseEnrollment.status == "enrolled",
                )
            )
        ).all()
    )
    if count >= row.capacity:
        raise HTTPException(409, "名额已满")

    ent_id = None
    free = bool(row.free_visit)
    if not free:
        cfg = await settings_svc.get_or_create(session)
        ent, _visit = await entitlement_svc.consume_for_booking(
            session, user_id=user_id, cfg=cfg, store_id=row.store_id
        )
        ent_id = ent.id
    e = CourseEnrollment(
        session_id=session_id,
        user_id=user_id,
        entitlement_id=ent_id,
        free_visit=free,
        status="enrolled",
    )
    session.add(e)
    await session.commit()
    await session.refresh(e)
    return e


async def process_quorum_deadlines(session: AsyncSession) -> int:
    now = time.time()
    rows = (
        await session.exec(
            select(CourseSession).where(
                CourseSession.mode == "quorum",
                CourseSession.status == "open",
                CourseSession.quorum_deadline_ts > 0,
                CourseSession.quorum_deadline_ts <= now,
            )
        )
    ).all()
    n = 0
    for row in rows:
        count = len(
            (
                await session.exec(
                    select(CourseEnrollment).where(
                        CourseEnrollment.session_id == row.id,
                        CourseEnrollment.status == "enrolled",
                    )
                )
            ).all()
        )
        if count < row.min_enroll:
            await cancel_session(session, session_id=int(row.id or 0))
            n += 1
        else:
            row.status = "confirmed"
            session.add(row)
            await session.commit()
    return n


def session_dict(row: CourseSession, *, enroll_count: int = 0, teacher_name: str = "") -> dict:
    return {
        "id": row.id,
        "teacher_id": row.teacher_id,
        "teacher_name": teacher_name,
        "store_id": row.store_id,
        "room_id": row.room_id,
        "start_ts": row.start_ts,
        "end_ts": row.end_ts,
        "mode": row.mode,
        "capacity": row.capacity,
        "min_enroll": row.min_enroll,
        "quorum_deadline_ts": row.quorum_deadline_ts,
        "free_visit": row.free_visit,
        "status": row.status,
        "title": row.title,
        "enroll_count": enroll_count,
        "remaining": max(0, row.capacity - enroll_count),
        "created_at": row.created_at,
    }


async def list_open_for_store(session: AsyncSession, store_id: int) -> list[dict]:
    rows = (
        await session.exec(
            select(CourseSession)
            .where(
                CourseSession.store_id == store_id,
                col(CourseSession.status).in_(["open", "confirmed"]),
                CourseSession.end_ts >= time.time(),
            )
            .order_by(CourseSession.start_ts)
        )
    ).all()
    out = []
    for row in rows:
        t = await session.get(Teacher, row.teacher_id)
        count = len(
            (
                await session.exec(
                    select(CourseEnrollment).where(
                        CourseEnrollment.session_id == row.id,
                        CourseEnrollment.status == "enrolled",
                    )
                )
            ).all()
        )
        out.append(session_dict(row, enroll_count=count, teacher_name=(t.name if t else "")))
    return out
