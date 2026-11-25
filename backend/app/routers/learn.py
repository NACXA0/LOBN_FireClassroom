from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.schemas import QuizSubmitBody, WrongNoteBody
from app.security.jwt_auth import current_user, current_user_optional
from app.services import learn as learn_svc

router = APIRouter(prefix="/api/learn", tags=["学习"])


@router.get("/courses")
async def list_courses(session: AsyncSession = Depends(get_session)):
    items = await learn_svc.list_courses(session, enabled_only=True)
    return {"items": [learn_svc.course_public(c) for c in items]}


@router.get("/courses/{course_id}")
async def course_detail(
    course_id: int,
    session: AsyncSession = Depends(get_session),
    user: User | None = Depends(current_user_optional),
):
    return await learn_svc.get_course_detail(session, course_id, user.id if user else None)


@router.get("/materials/{material_id}/open")
async def open_material(
    material_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    return await learn_svc.open_material(session, material_id, user.id or 0)


@router.get("/quizzes")
async def list_quizzes(
    session: AsyncSession = Depends(get_session),
    user: User | None = Depends(current_user_optional),
):
    return {"items": await learn_svc.list_quizzes(session, user.id if user else None)}


@router.get("/quizzes/{quiz_id}")
async def get_quiz(
    quiz_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    return await learn_svc.get_quiz_for_take(session, quiz_id, user.id or 0)


@router.post("/quizzes/{quiz_id}/submit")
async def submit_quiz(
    quiz_id: int,
    body: QuizSubmitBody,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    return await learn_svc.submit_quiz(session, quiz_id, user.id or 0, body.answers)


@router.get("/dashboard")
async def learn_dashboard(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    return await learn_svc.user_dashboard(session, user.id or 0)


@router.get("/wrongs")
async def learn_wrongs(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    return await learn_svc.list_wrongs(session, user.id or 0)


@router.post("/wrongs/{question_id}/note")
async def learn_wrong_note(
    question_id: int,
    body: WrongNoteBody,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    return await learn_svc.save_wrong_note(session, user.id or 0, question_id, body.note)


@router.get("/weekly")
async def learn_weekly(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    return await learn_svc.weekly_report(session, user.id or 0)
