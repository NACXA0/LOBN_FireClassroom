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


# —— 学习仪表盘 / 错题 / 周报 ——

PASS_BAND = 0.05  # 区间半宽
UNLOCK_QUESTIONS = 10
PRECISE_QUESTIONS = 50


def _attempt_details(row: QuizAttempt) -> list[dict]:
    try:
        data = json.loads(row.detail or "[]")
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


async def _user_attempts(session: AsyncSession, user_id: int) -> list[QuizAttempt]:
    return list(
        (
            await session.exec(
                select(QuizAttempt)
                .where(QuizAttempt.user_id == user_id)
                .order_by(QuizAttempt.created_at.desc(), QuizAttempt.id.desc())
            )
        ).all()
    )


async def _question_bank_size(session: AsyncSession) -> int:
    rows = list((await session.exec(select(QuizQuestion))).all())
    return len(rows)


def _collect_question_stats(attempts: list[QuizAttempt]) -> tuple[list[bool], set[int], dict[int, dict]]:
    """按时间从旧到新扫一遍，得到逐题对错序列、做对过的题、每题最新状态。"""
    chronological = list(reversed(attempts))
    sequence: list[bool] = []
    ever_correct: set[int] = set()
    latest: dict[int, dict] = {}
    for att in chronological:
        for item in _attempt_details(att):
            qid = int(item.get("question_id") or 0)
            if not qid:
                continue
            ok = bool(item.get("correct"))
            sequence.append(ok)
            if ok:
                ever_correct.add(qid)
            latest[qid] = {
                "question_id": qid,
                "correct": ok,
                "given": item.get("given") or [],
                "answer": item.get("answer") or [],
                "quiz_id": att.quiz_id,
                "attempt_id": att.id,
                "at": att.created_at,
            }
    return sequence, ever_correct, latest


def _pass_rate_payload(sequence: list[bool], ever_correct: set[int], bank_size: int) -> dict:
    n = len(sequence)
    mastery = (len(ever_correct) / bank_size) if bank_size > 0 else 0.0
    recent = sequence[-20:] if sequence else []
    recent_rate = (sum(1 for x in recent if x) / len(recent)) if recent else 0.0
    point = max(0.0, min(1.0, 0.7 * recent_rate + 0.3 * mastery))
    if n < UNLOCK_QUESTIONS:
        return {
            "tier": "locked",
            "answered": n,
            "unlock_at": UNLOCK_QUESTIONS,
            "pass_rate": None,
            "pass_rate_low": None,
            "pass_rate_high": None,
            "basis": f"基于最近 {len(recent)} 题 + 题库掌握度",
            "formula": "0.7*近20题正确率 + 0.3*已做对题占题库比例",
        }
    if n < PRECISE_QUESTIONS:
        return {
            "tier": "band",
            "answered": n,
            "unlock_at": UNLOCK_QUESTIONS,
            "pass_rate": round(point, 4),
            "pass_rate_low": round(max(0.0, point - PASS_BAND), 4),
            "pass_rate_high": round(min(1.0, point + PASS_BAND), 4),
            "basis": f"基于最近 {len(recent)} 题 + 题库掌握度",
            "formula": "0.7*近20题正确率 + 0.3*已做对题占题库比例",
        }
    return {
        "tier": "precise",
        "answered": n,
        "unlock_at": UNLOCK_QUESTIONS,
        "pass_rate": round(point, 4),
        "pass_rate_low": None,
        "pass_rate_high": None,
        "basis": f"基于最近 {len(recent)} 题 + 题库掌握度",
        "formula": "0.7*近20题正确率 + 0.3*已做对题占题库比例",
    }


async def _study_minutes(session: AsyncSession, user_id: int, *, since: float | None = None) -> int:
    from app.models import Attendance

    q = select(Attendance).where(Attendance.user_id == user_id)
    rows = list((await session.exec(q)).all())
    total = 0
    for r in rows:
        if since is not None and (r.started_at or r.created_at) < since:
            continue
        total += max(0, int(r.minutes or 0))
    return total


async def user_dashboard(session: AsyncSession, user_id: int) -> dict:
    from app.services.site_settings import shanghai_week_bounds

    attempts = await _user_attempts(session, user_id)
    sequence, ever_correct, latest = _collect_question_stats(attempts)
    bank = await _question_bank_size(session)
    pass_payload = _pass_rate_payload(sequence, ever_correct, bank)

    open_wrongs = [v for v in latest.values() if not v["correct"]]
    conquered = [v for v in latest.values() if v["correct"] and v["question_id"] in {
        qid for qid, st in latest.items() if st["correct"]
    }]
    # 曾经错过且现在对了
    conquered_ids = []
    for qid, st in latest.items():
        if st["correct"]:
            # 是否曾错过：在序列里该题出现过错
            conquered_ids.append(qid)
    # 攻克：当前正确，且历史上有过错（简单：从 chronological 判断）
    ever_wrong: set[int] = set()
    for att in reversed(attempts):
        for item in _attempt_details(att):
            qid = int(item.get("question_id") or 0)
            if qid and not item.get("correct"):
                ever_wrong.add(qid)
    conquered_n = sum(1 for qid in ever_wrong if latest.get(qid, {}).get("correct"))
    open_n = len(open_wrongs)
    conquer_rate = (conquered_n / len(ever_wrong)) if ever_wrong else None

    week_start, _ = shanghai_week_bounds(time.time())
    week_minutes = await _study_minutes(session, user_id, since=week_start)
    today_start = week_start  # 用本地日再算
    from app.services.site_settings import local_dt
    import datetime as _dt

    now_local = local_dt(time.time())
    day0 = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    today_ts = day0.timestamp()
    today_minutes = await _study_minutes(session, user_id, since=today_ts)

    # 模考趋势：最近 8 次 attempt 得分率
    trend = []
    for att in list(reversed(attempts[:8])):
        rate = (att.score / att.total) if att.total else 0.0
        trend.append(
            {
                "attempt_id": att.id,
                "quiz_id": att.quiz_id,
                "score": att.score,
                "total": att.total,
                "rate": round(rate, 4),
                "at": att.created_at,
            }
        )

    # 周对比正确率
    last_week_start = week_start - 7 * 86400
    this_week_seq = []
    last_week_seq = []
    for att in reversed(attempts):
        for item in _attempt_details(att):
            ok = bool(item.get("correct"))
            if att.created_at >= week_start:
                this_week_seq.append(ok)
            elif att.created_at >= last_week_start:
                last_week_seq.append(ok)
    this_rate = (sum(this_week_seq) / len(this_week_seq)) if this_week_seq else None
    last_rate = (sum(last_week_seq) / len(last_week_seq)) if last_week_seq else None
    trend_arrow = None
    if this_rate is not None and last_rate is not None and len(this_week_seq) >= 10 and len(last_week_seq) >= 10:
        if this_rate > last_rate + 0.02:
            trend_arrow = "up"
        elif this_rate < last_rate - 0.02:
            trend_arrow = "down"
        else:
            trend_arrow = "flat"

    quizzes = await list_quizzes(session, user_id)
    next_quiz = next((q for q in quizzes if not q.get("locked")), None)

    today_task = None
    if open_n > 0:
        today_task = {"kind": "review_wrongs", "label": f"复习 {open_n} 道错题", "count": open_n}
    elif next_quiz:
        today_task = {
            "kind": "continue_quiz",
            "label": "继续一套测验",
            "quiz_id": next_quiz["id"],
            "title": next_quiz["title"],
        }

    weak = None
    if open_wrongs:
        # 最近错过的测验
        by_quiz: dict[int, int] = {}
        for w in open_wrongs:
            by_quiz[w["quiz_id"]] = by_quiz.get(w["quiz_id"], 0) + 1
        qid, cnt = max(by_quiz.items(), key=lambda x: x[1])
        quiz = await session.get(Quiz, qid)
        weak = {"quiz_id": qid, "title": quiz.title if quiz else f"测验 {qid}", "wrong_count": cnt}

    return {
        **pass_payload,
        "open_wrongs": open_n,
        "conquered_wrongs": conquered_n,
        "conquer_rate": round(conquer_rate, 4) if conquer_rate is not None else None,
        "week_minutes": week_minutes,
        "today_minutes": today_minutes,
        "trend": trend,
        "trend_arrow": trend_arrow,
        "today_task": today_task,
        "weak": weak,
        "next_quiz": next_quiz,
        "has_mock": len(attempts) > 0,
    }


async def list_wrongs(session: AsyncSession, user_id: int) -> dict:
    from app.models import WrongAnnotation

    attempts = await _user_attempts(session, user_id)
    _, _, latest = _collect_question_stats(attempts)
    ever_wrong: set[int] = set()
    for att in reversed(attempts):
        for item in _attempt_details(att):
            qid = int(item.get("question_id") or 0)
            if qid and not item.get("correct"):
                ever_wrong.add(qid)

    notes = {
        n.question_id: n.note
        for n in (
            await session.exec(select(WrongAnnotation).where(WrongAnnotation.user_id == user_id))
        ).all()
    }

    groups: dict[int, list] = {}
    for qid in ever_wrong:
        st = latest.get(qid)
        if not st:
            continue
        qq = await session.get(QuizQuestion, qid)
        quiz = await session.get(Quiz, st["quiz_id"])
        item = {
            "question_id": qid,
            "quiz_id": st["quiz_id"],
            "quiz_title": quiz.title if quiz else "",
            "stem": qq.stem if qq else "",
            "conquered": bool(st.get("correct")),
            "given": st.get("given") or [],
            "answer": st.get("answer") or [],
            "note": notes.get(qid) or "",
            "at": st.get("at") or 0,
        }
        groups.setdefault(st["quiz_id"], []).append(item)

    out = []
    for quiz_id, items in groups.items():
        title = items[0]["quiz_title"] if items else ""
        items.sort(key=lambda x: (x["conquered"], -(x["at"] or 0)))
        out.append({"quiz_id": quiz_id, "quiz_title": title, "items": items})
    out.sort(key=lambda g: g["quiz_id"])
    return {"groups": out, "open_count": sum(1 for g in out for i in g["items"] if not i["conquered"])}


async def save_wrong_note(session: AsyncSession, user_id: int, question_id: int, note: str) -> dict:
    from app.models import WrongAnnotation

    qq = await session.get(QuizQuestion, question_id)
    if qq is None:
        raise HTTPException(404, "题目不存在")
    row = (
        await session.exec(
            select(WrongAnnotation).where(
                WrongAnnotation.user_id == user_id,
                WrongAnnotation.question_id == question_id,
            )
        )
    ).first()
    text = (note or "").strip()[:500]
    if row is None:
        row = WrongAnnotation(user_id=user_id, question_id=question_id, note=text)
        session.add(row)
    else:
        row.note = text
        row.updated_at = time.time()
    await session.commit()
    await session.refresh(row)
    return {"question_id": question_id, "note": row.note}


async def weekly_report(session: AsyncSession, user_id: int) -> dict:
    from app.services.site_settings import shanghai_week_bounds

    week_start, week_end = shanghai_week_bounds(time.time())
    last_start = week_start - 7 * 86400
    attempts = await _user_attempts(session, user_id)
    this_attempts = [a for a in attempts if week_start <= a.created_at < week_end]
    last_attempts = [a for a in attempts if last_start <= a.created_at < week_start]

    def _rate(atts: list[QuizAttempt]) -> float | None:
        seq = []
        for a in atts:
            for item in _attempt_details(a):
                seq.append(bool(item.get("correct")))
        if not seq:
            return None
        return round(sum(1 for x in seq if x) / len(seq), 4)

    this_rate = _rate(this_attempts)
    last_rate = _rate(last_attempts)
    arrow = None
    if this_rate is not None and last_rate is not None:
        if this_rate > last_rate + 0.02:
            arrow = "up"
        elif this_rate < last_rate - 0.02:
            arrow = "down"
        else:
            arrow = "flat"

    _, _, latest = _collect_question_stats(attempts)
    conquered_this_week = 0
    for att in this_attempts:
        for item in _attempt_details(att):
            qid = int(item.get("question_id") or 0)
            if qid and item.get("correct") and latest.get(qid, {}).get("correct"):
                conquered_this_week += 1

    return {
        "week_start": week_start,
        "week_end": week_end,
        "minutes": await _study_minutes(session, user_id, since=week_start),
        "attempt_count": len(this_attempts),
        "correct_rate": this_rate,
        "last_week_correct_rate": last_rate,
        "trend_arrow": arrow,
        "conquered": conquered_this_week,
    }
