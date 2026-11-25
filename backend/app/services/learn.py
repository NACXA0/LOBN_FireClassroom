from __future__ import annotations

import csv
import io
import json
import time

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Course, CourseMaterial, Quiz, QuizAttempt, QuizQuestion
from app.services import shop as shop_svc


def _parse_images(raw: str | None) -> list[str]:
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [str(x).strip() for x in data if str(x).strip()]


def material_public(m: CourseMaterial, *, locked: bool) -> dict:
    d = {
        "id": m.id,
        "course_id": m.course_id,
        "title": m.title,
        "kind": m.kind,
        "require_pack": bool(m.require_pack),
        "locked": locked,
        "sort_order": m.sort_order,
    }
    if locked:
        d["file_url"] = ""
        d["image_urls"] = []
    else:
        d["file_url"] = m.file_url or ""
        d["image_urls"] = _parse_images(m.image_urls)
    return d


def course_public(c: Course) -> dict:
    return {
        "id": c.id,
        "title": c.title,
        "cover_url": c.cover_url or "",
        "sort_order": c.sort_order,
        "enabled": c.enabled,
    }


def quiz_public(q: Quiz, *, locked: bool, question_count: int = 0) -> dict:
    return {
        "id": q.id,
        "title": q.title,
        "course_id": q.course_id,
        "require_pack": bool(q.require_pack),
        "locked": locked,
        "question_count": question_count,
        "enabled": q.enabled,
        "sort_order": q.sort_order,
    }


def question_public(qq: QuizQuestion, *, with_answer: bool = False) -> dict:
    try:
        options = json.loads(qq.options or "[]")
    except json.JSONDecodeError:
        options = []
    d = {
        "id": qq.id,
        "kind": qq.kind,
        "stem": qq.stem,
        "options": options if isinstance(options, list) else [],
        "sort_order": qq.sort_order,
    }
    if with_answer:
        try:
            d["answer"] = json.loads(qq.answer or "[]")
        except json.JSONDecodeError:
            d["answer"] = []
    return d


async def list_courses(session: AsyncSession, *, enabled_only: bool = True) -> list[Course]:
    q = select(Course)
    if enabled_only:
        q = q.where(Course.enabled == True)  # noqa: E712
    return list((await session.exec(q.order_by(Course.sort_order, Course.id))).all())


async def get_course_detail(session: AsyncSession, course_id: int, user_id: int | None) -> dict:
    course = await session.get(Course, course_id)
    if course is None or not course.enabled:
        raise HTTPException(404, "课程不存在")
    mats = list(
        (
            await session.exec(
                select(CourseMaterial)
                .where(
                    CourseMaterial.course_id == course_id,
                    CourseMaterial.enabled == True,  # noqa: E712
                )
                .order_by(CourseMaterial.sort_order, CourseMaterial.id)
            )
        ).all()
    )
    has_pack = False
    if user_id:
        has_pack = await shop_svc.user_has_course_access(session, user_id, course_id)
    items = []
    for m in mats:
        locked = bool(m.require_pack) and not has_pack
        items.append(material_public(m, locked=locked))
    return {**course_public(course), "materials": items, "has_pack": has_pack}


async def open_material(session: AsyncSession, material_id: int, user_id: int) -> dict:
    m = await session.get(CourseMaterial, material_id)
    if m is None or not m.enabled:
        raise HTTPException(404, "课件不存在")
    course = await session.get(Course, m.course_id)
    if course is None or not course.enabled:
        raise HTTPException(404, "课程不存在")
    if m.require_pack:
        ok = await shop_svc.user_has_course_access(session, user_id, m.course_id)
        if not ok:
            raise HTTPException(403, "需购买套餐")
    return material_public(m, locked=False)


async def list_quizzes(session: AsyncSession, user_id: int | None) -> list[dict]:
    rows = list(
        (
            await session.exec(
                select(Quiz)
                .where(Quiz.enabled == True)  # noqa: E712
                .order_by(Quiz.sort_order, Quiz.id)
            )
        ).all()
    )
    out = []
    for q in rows:
        count = (
            await session.exec(select(QuizQuestion).where(QuizQuestion.quiz_id == q.id))
        ).all()
        locked = False
        if q.require_pack:
            if not user_id:
                locked = True
            else:
                locked = not await shop_svc.user_has_course_access(session, user_id, q.course_id)
        out.append(quiz_public(q, locked=locked, question_count=len(list(count))))
    return out


async def get_quiz_for_take(session: AsyncSession, quiz_id: int, user_id: int) -> dict:
    quiz = await session.get(Quiz, quiz_id)
    if quiz is None or not quiz.enabled:
        raise HTTPException(404, "测试不存在")
    if quiz.require_pack:
        ok = await shop_svc.user_has_course_access(session, user_id, quiz.course_id)
        if not ok:
            raise HTTPException(403, "需购买套餐")
    qs = list(
        (
            await session.exec(
                select(QuizQuestion)
                .where(QuizQuestion.quiz_id == quiz_id)
                .order_by(QuizQuestion.sort_order, QuizQuestion.id)
            )
        ).all()
    )
    return {
        **quiz_public(quiz, locked=False, question_count=len(qs)),
        "questions": [question_public(qq, with_answer=False) for qq in qs],
    }


async def submit_quiz(
    session: AsyncSession, quiz_id: int, user_id: int, answers: dict[str, list[int]]
) -> dict:
    quiz = await session.get(Quiz, quiz_id)
    if quiz is None or not quiz.enabled:
        raise HTTPException(404, "测试不存在")
    if quiz.require_pack:
        ok = await shop_svc.user_has_course_access(session, user_id, quiz.course_id)
        if not ok:
            raise HTTPException(403, "需购买套餐")
    qs = list(
        (
            await session.exec(
                select(QuizQuestion)
                .where(QuizQuestion.quiz_id == quiz_id)
                .order_by(QuizQuestion.sort_order, QuizQuestion.id)
            )
        ).all()
    )
    score = 0
    detail = []
    for qq in qs:
        try:
            correct = sorted(json.loads(qq.answer or "[]"))
        except json.JSONDecodeError:
            correct = []
        if not isinstance(correct, list):
            correct = []
        correct = [int(x) for x in correct]
        given = sorted([int(x) for x in (answers.get(str(qq.id)) or answers.get(qq.id) or [])])  # type: ignore[arg-type]
        ok = given == correct
        if ok:
            score += 1
        detail.append({"question_id": qq.id, "correct": ok, "answer": correct, "given": given})
    total = len(qs)
    attempt = QuizAttempt(
        user_id=user_id,
        quiz_id=quiz_id,
        score=score,
        total=total,
        detail=json.dumps(detail, ensure_ascii=False),
    )
    session.add(attempt)
    await session.commit()
    await session.refresh(attempt)
    return {
        "attempt_id": attempt.id,
        "score": score,
        "total": total,
        "detail": detail,
    }


# —— 管理端 ——


async def admin_create_course(session: AsyncSession, **kwargs) -> Course:
    row = Course(**kwargs)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def admin_update_course(session: AsyncSession, course_id: int, data: dict) -> Course:
    row = await session.get(Course, course_id)
    if row is None:
        raise HTTPException(404, "课程不存在")
    for k, v in data.items():
        if v is not None and hasattr(row, k):
            setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


async def admin_create_material(session: AsyncSession, **kwargs) -> CourseMaterial:
    kind = kwargs.get("kind")
    if kind not in ("pdf", "word", "ppt", "images"):
        raise HTTPException(400, "课件类型无效")
    if "image_urls" in kwargs and isinstance(kwargs["image_urls"], list):
        kwargs["image_urls"] = json.dumps(kwargs["image_urls"], ensure_ascii=False)
    row = CourseMaterial(**kwargs)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def admin_update_material(session: AsyncSession, material_id: int, data: dict) -> CourseMaterial:
    row = await session.get(CourseMaterial, material_id)
    if row is None:
        raise HTTPException(404, "课件不存在")
    if "image_urls" in data and isinstance(data["image_urls"], list):
        data["image_urls"] = json.dumps(data["image_urls"], ensure_ascii=False)
    for k, v in data.items():
        if v is not None and hasattr(row, k):
            setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


async def admin_list_materials(session: AsyncSession, course_id: int) -> list[CourseMaterial]:
    return list(
        (
            await session.exec(
                select(CourseMaterial)
                .where(CourseMaterial.course_id == course_id)
                .order_by(CourseMaterial.sort_order, CourseMaterial.id)
            )
        ).all()
    )


async def admin_create_quiz(session: AsyncSession, **kwargs) -> Quiz:
    row = Quiz(**kwargs)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def admin_update_quiz(session: AsyncSession, quiz_id: int, data: dict) -> Quiz:
    row = await session.get(Quiz, quiz_id)
    if row is None:
        raise HTTPException(404, "测试不存在")
    for k, v in data.items():
        if v is not None and hasattr(row, k):
            setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


async def admin_list_quizzes(session: AsyncSession) -> list[Quiz]:
    return list((await session.exec(select(Quiz).order_by(Quiz.sort_order, Quiz.id))).all())


async def admin_list_questions(session: AsyncSession, quiz_id: int) -> list[QuizQuestion]:
    return list(
        (
            await session.exec(
                select(QuizQuestion)
                .where(QuizQuestion.quiz_id == quiz_id)
                .order_by(QuizQuestion.sort_order, QuizQuestion.id)
            )
        ).all()
    )


def _normalize_kind(raw: str) -> str:
    t = (raw or "").strip().lower()
    mapping = {
        "single": "single",
        "单选": "single",
        "单选题": "single",
        "multi": "multi",
        "多选": "multi",
        "多选题": "multi",
        "judge": "judge",
        "判断": "judge",
        "判断题": "judge",
    }
    return mapping.get(t, "")


async def import_questions(
    session: AsyncSession, quiz_id: int, *, text: str, fmt: str = "csv"
) -> dict:
    quiz = await session.get(Quiz, quiz_id)
    if quiz is None:
        raise HTTPException(404, "测试不存在")
    rows_in: list[dict] = []
    if fmt == "json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise HTTPException(400, f"JSON 无效: {e}") from e
        if not isinstance(data, list):
            raise HTTPException(400, "JSON 须为数组")
        rows_in = [x for x in data if isinstance(x, dict)]
    else:
        reader = csv.DictReader(io.StringIO(text))
        rows_in = list(reader)

    created = 0
    for i, raw in enumerate(rows_in):
        kind = _normalize_kind(str(raw.get("kind") or raw.get("题型") or ""))
        stem = str(raw.get("stem") or raw.get("题干") or "").strip()
        if not kind or not stem:
            continue
        options_raw = raw.get("options") or raw.get("选项") or "[]"
        if isinstance(options_raw, list):
            options = [str(x) for x in options_raw]
        else:
            s = str(options_raw).strip()
            if s.startswith("["):
                try:
                    options = [str(x) for x in json.loads(s)]
                except json.JSONDecodeError:
                    options = [p.strip() for p in s.split("|") if p.strip()]
            else:
                options = [p.strip() for p in s.split("|") if p.strip()]
        if kind == "judge" and not options:
            options = ["正确", "错误"]
        answer_raw = raw.get("answer") or raw.get("答案") or "[]"
        if isinstance(answer_raw, list):
            answer = [int(x) for x in answer_raw]
        else:
            s = str(answer_raw).strip()
            if s.startswith("["):
                try:
                    answer = [int(x) for x in json.loads(s)]
                except (json.JSONDecodeError, ValueError):
                    answer = []
            else:
                # 支持 "0" 或 "0,2" 或 "正确"
                parts = [p.strip() for p in s.replace("|", ",").split(",") if p.strip()]
                answer = []
                for p in parts:
                    if p.isdigit():
                        answer.append(int(p))
                    elif p in ("正确", "对", "true", "True", "Y"):
                        answer.append(0)
                    elif p in ("错误", "错", "false", "False", "N"):
                        answer.append(1)
        qq = QuizQuestion(
            quiz_id=quiz_id,
            kind=kind,
            stem=stem,
            options=json.dumps(options, ensure_ascii=False),
            answer=json.dumps(answer, ensure_ascii=False),
            sort_order=i,
        )
        session.add(qq)
        created += 1
    await session.commit()
    return {"imported": created}
