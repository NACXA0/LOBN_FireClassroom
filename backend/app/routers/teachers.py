from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import Teacher
from app.services import teachers as teachers_svc

router = APIRouter(prefix="/api/teachers", tags=["老师"])


@router.get("/board")
async def teacher_board(
    store_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    return await teachers_svc.board(session, store_id=store_id)


@router.get("/week")
async def teacher_week(
    from_ts: float | None = Query(default=None),
    store_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    return await teachers_svc.week_board(session, from_ts, store_id=store_id)


@router.get("/{teacher_id}")
async def teacher_detail(teacher_id: int, session: AsyncSession = Depends(get_session)):
    t = await session.get(Teacher, teacher_id)
    if not t or not t.enabled:
        raise HTTPException(404, "教师不存在")
    return teachers_svc.teacher_public(t)
