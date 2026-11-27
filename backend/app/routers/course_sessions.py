"""约课：学员报名 + 教师/店长管理。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import CourseEnrollment, CourseSession, Teacher, User
from app.security.jwt_auth import current_user
from app.security.staff_auth import StaffPrincipal, current_staff
from app.services import course_session as cs_svc
from app.services import teacher_bind

router = APIRouter(tags=["约课"])


class CourseCreateBody(BaseModel):
    store_id: int
    start_ts: float
    end_ts: float
    mode: str = "scheduled"
    capacity: int = 12
    min_enroll: int = 1
    quorum_deadline_ts: float = 0
    title: str = ""


class ConfirmBody(BaseModel):
    free_visit: bool = False


@router.get("/api/course-sessions")
async def list_open(
    store_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    from app.services.stores import get_store_room

    store, _ = await get_store_room(session, store_id)
    items = await cs_svc.list_open_for_store(session, int(store.id or 0))
    return {"items": items}


@router.get("/api/course-sessions/{session_id}")
async def get_one(session_id: int, session: AsyncSession = Depends(get_session)):
    row = await session.get(CourseSession, session_id)
    if not row:
        raise HTTPException(404, "约课不存在")
    t = await session.get(Teacher, row.teacher_id)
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
    return cs_svc.session_dict(row, enroll_count=count, teacher_name=(t.name if t else ""))


@router.post("/api/course-sessions/{session_id}/enroll")
async def enroll(
    session_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    e = await cs_svc.enroll(session, session_id=session_id, user_id=int(user.id or 0))
    return {"ok": True, "enrollment_id": e.id}


@router.post("/api/admin/course-sessions")
async def teacher_create(
    body: CourseCreateBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    row = await cs_svc.create_pending(
        session,
        teacher_id=int(staff.teacher_id or 0),
        store_id=body.store_id,
        start_ts=body.start_ts,
        end_ts=body.end_ts,
        mode=body.mode,
        capacity=body.capacity,
        min_enroll=body.min_enroll,
        quorum_deadline_ts=body.quorum_deadline_ts,
        title=body.title,
    )
    return cs_svc.session_dict(row)


@router.get("/api/admin/course-sessions")
async def admin_list(
    store_id: int | None = Query(default=None),
    mine: bool = Query(default=False),
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    q = select(CourseSession).order_by(CourseSession.start_ts.desc())
    if mine or staff.in_teacher_console:
        staff.require_teacher()
        q = q.where(CourseSession.teacher_id == staff.teacher_id)
    else:
        staff.require_store_ops()
        sid = store_id or staff.active_store_id
        if not sid:
            raise HTTPException(400, "需要门店")
        q = q.where(CourseSession.store_id == int(sid))
    rows = (await session.exec(q.limit(100))).all()
    items = []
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
        items.append(
            cs_svc.session_dict(row, enroll_count=count, teacher_name=(t.name if t else ""))
        )
    return {"items": items}


@router.post("/api/admin/course-sessions/{session_id}/confirm")
async def confirm(
    session_id: int,
    body: ConfirmBody | None = None,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_store_ops()
    if not staff.is_store_manager() and not staff.legacy:
        raise HTTPException(403, "仅店长可确认约课")
    row = await cs_svc.manager_confirm(
        session, session_id=session_id, free_visit=bool(body and body.free_visit)
    )
    return cs_svc.session_dict(row)


@router.post("/api/admin/course-sessions/{session_id}/cancel")
async def cancel(
    session_id: int,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    row = await session.get(CourseSession, session_id)
    if not row:
        raise HTTPException(404, "约课不存在")
    by_teacher = False
    if staff.in_teacher_console:
        staff.require_teacher()
        if row.teacher_id != staff.teacher_id:
            raise HTTPException(403, "无权取消")
        by_teacher = True
    else:
        staff.require_store_ops()
    out = await cs_svc.cancel_session(session, session_id=session_id, by_teacher=by_teacher)
    return cs_svc.session_dict(out)


@router.get("/api/admin/teacher/me")
async def teacher_me(
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    t = await session.get(Teacher, staff.teacher_id)
    if not t:
        raise HTTPException(404, "教师不存在")
    binds = await teacher_bind.bound_store_ids(session, int(t.id or 0))
    favs = await teacher_bind.favorite_store_ids(session, int(t.id or 0))
    return {**teacher_bind.teacher_public_dict(t), "bound_store_ids": binds, "favorite_store_ids": favs}


class TeacherProfileBody(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    bio: str = ""
    subjects: str = ""
    title: str = ""


@router.patch("/api/admin/teacher/me")
async def teacher_profile(
    body: TeacherProfileBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    t = await session.get(Teacher, staff.teacher_id)
    if not t:
        raise HTTPException(404, "教师不存在")
    t.name = body.name.strip()
    t.bio = (body.bio or "").strip()[:500]
    t.subjects = (body.subjects or "").strip()[:120]
    t.title = (body.title or "").strip()[:40]
    if t.status == "invited":
        t.status = "active"
    session.add(t)
    await session.commit()
    return teacher_bind.teacher_public_dict(t)


class FavoriteBody(BaseModel):
    store_id: int
    on: bool = True


@router.post("/api/admin/teacher/favorites")
async def teacher_fav(
    body: FavoriteBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    await teacher_bind.set_favorite(
        session, teacher_id=int(staff.teacher_id or 0), store_id=body.store_id, on=body.on
    )
    return {"ok": True}


class ScheduleMoveBody(BaseModel):
    start_ts: float
    end_ts: float


@router.get("/api/admin/teacher/schedule")
async def teacher_schedule(
    from_ts: float | None = Query(default=None),
    to_ts: float | None = Query(default=None),
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    """教师甘特：自己的值班 + 约课。"""
    import time

    from app.models import TeacherShift
    from app.services import schedule_conflict

    staff.require_teacher()
    tid = int(staff.teacher_id or 0)
    now = time.time()
    start = from_ts if from_ts is not None else now - 86400
    end = to_ts if to_ts is not None else now + 14 * 86400
    shifts = (
        await session.exec(
            select(TeacherShift)
            .where(
                TeacherShift.teacher_id == tid,
                TeacherShift.start_ts < end,
                TeacherShift.end_ts > start,
            )
            .order_by(TeacherShift.start_ts)
        )
    ).all()
    sessions = (
        await session.exec(
            select(CourseSession)
            .where(
                CourseSession.teacher_id == tid,
                CourseSession.start_ts < end,
                CourseSession.end_ts > start,
            )
            .order_by(CourseSession.start_ts)
        )
    ).all()
    return {
        "shifts": [
            {
                "id": s.id,
                "kind": "shift",
                "room_id": s.room_id,
                "start_ts": s.start_ts,
                "end_ts": s.end_ts,
                "capacity": s.capacity,
            }
            for s in shifts
        ],
        "sessions": [
            cs_svc.session_dict(row)
            | {"kind": "session"}
            for row in sessions
        ],
        # 供前端松手后本地预判冲突
        "conflict_hint": schedule_conflict.ACTIVE_SESSION,
    }


@router.patch("/api/admin/teacher/schedule/shifts/{shift_id}")
async def teacher_move_shift(
    shift_id: int,
    body: ScheduleMoveBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    from app.models import TeacherShift
    from app.services import schedule_conflict

    staff.require_teacher()
    row = await session.get(TeacherShift, shift_id)
    if not row or row.teacher_id != staff.teacher_id:
        raise HTTPException(404, "排班不存在")
    await schedule_conflict.assert_teacher_free(
        session,
        teacher_id=int(staff.teacher_id or 0),
        start_ts=body.start_ts,
        end_ts=body.end_ts,
        exclude_shift_id=shift_id,
    )
    row.start_ts = body.start_ts
    row.end_ts = body.end_ts
    session.add(row)
    await session.commit()
    return {"id": row.id, "start_ts": row.start_ts, "end_ts": row.end_ts}


@router.delete("/api/admin/teacher/schedule/shifts/{shift_id}")
async def teacher_delete_shift(
    shift_id: int,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    from app.models import TeacherShift

    staff.require_teacher()
    row = await session.get(TeacherShift, shift_id)
    if not row or row.teacher_id != staff.teacher_id:
        raise HTTPException(404, "排班不存在")
    await session.delete(row)
    await session.commit()
    return {"ok": True}


@router.patch("/api/admin/teacher/schedule/sessions/{session_id}")
async def teacher_move_session(
    session_id: int,
    body: ScheduleMoveBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    from app.services import schedule_conflict

    staff.require_teacher()
    row = await session.get(CourseSession, session_id)
    if not row or row.teacher_id != staff.teacher_id:
        raise HTTPException(404, "约课不存在")
    if row.status not in ("pending", "open", "confirmed"):
        raise HTTPException(400, "当前状态不可改时")
    await schedule_conflict.assert_slot_free(
        session,
        teacher_id=int(staff.teacher_id or 0),
        room_id=int(row.room_id),
        start_ts=body.start_ts,
        end_ts=body.end_ts,
        exclude_session_id=session_id,
    )
    row.start_ts = body.start_ts
    row.end_ts = body.end_ts
    session.add(row)
    await session.commit()
    return cs_svc.session_dict(row)
