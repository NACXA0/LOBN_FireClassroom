"""教师店绑定与收藏。"""

from __future__ import annotations

import time

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import StaffAccount, Teacher, TeacherStoreBind, TeacherStoreFavorite
from app.security.staff_auth import normalize_phone


async def get_teacher_by_phone(session: AsyncSession, phone: str) -> Teacher | None:
    p = normalize_phone(phone)
    if not p:
        return None
    return (await session.exec(select(Teacher).where(Teacher.phone == p))).first()


async def get_teacher_by_account(session: AsyncSession, account_id: int) -> Teacher | None:
    acc = await session.get(StaffAccount, account_id)
    if not acc:
        return None
    return await get_teacher_by_phone(session, acc.phone)


async def ensure_bound(session: AsyncSession, teacher_id: int, store_id: int) -> TeacherStoreBind:
    row = (
        await session.exec(
            select(TeacherStoreBind).where(
                TeacherStoreBind.teacher_id == teacher_id,
                TeacherStoreBind.store_id == store_id,
            )
        )
    ).first()
    if not row:
        raise HTTPException(403, "未绑定该门店")
    return row


async def bound_store_ids(session: AsyncSession, teacher_id: int) -> list[int]:
    rows = (
        await session.exec(select(TeacherStoreBind).where(TeacherStoreBind.teacher_id == teacher_id))
    ).all()
    return [int(r.store_id) for r in rows]


async def favorite_store_ids(session: AsyncSession, teacher_id: int) -> list[int]:
    rows = (
        await session.exec(
            select(TeacherStoreFavorite).where(TeacherStoreFavorite.teacher_id == teacher_id)
        )
    ).all()
    return [int(r.store_id) for r in rows]


async def bind_phone_to_store(
    session: AsyncSession, *, phone: str, store_id: int, name: str = ""
) -> Teacher:
    p = normalize_phone(phone)
    if len(p) < 11:
        raise HTTPException(400, "手机号无效")
    teacher = await get_teacher_by_phone(session, p)
    if teacher is None:
        teacher = Teacher(
            phone=p,
            name=(name or "教师").strip() or "教师",
            status="invited",
            enabled=True,
            school_id=store_id,
        )
        session.add(teacher)
        await session.flush()
    existing = (
        await session.exec(
            select(TeacherStoreBind).where(
                TeacherStoreBind.teacher_id == teacher.id,
                TeacherStoreBind.store_id == store_id,
            )
        )
    ).first()
    if not existing:
        session.add(TeacherStoreBind(teacher_id=int(teacher.id or 0), store_id=store_id))
    # 确保可登录的 StaffAccount
    acc = (await session.exec(select(StaffAccount).where(StaffAccount.phone == p))).first()
    if acc is None:
        session.add(StaffAccount(phone=p, created_at=time.time(), updated_at=time.time()))
    await session.commit()
    await session.refresh(teacher)
    return teacher


async def unbind_store(session: AsyncSession, *, teacher_id: int, store_id: int) -> None:
    bind = (
        await session.exec(
            select(TeacherStoreBind).where(
                TeacherStoreBind.teacher_id == teacher_id,
                TeacherStoreBind.store_id == store_id,
            )
        )
    ).first()
    if bind:
        await session.delete(bind)
    fav = (
        await session.exec(
            select(TeacherStoreFavorite).where(
                TeacherStoreFavorite.teacher_id == teacher_id,
                TeacherStoreFavorite.store_id == store_id,
            )
        )
    ).first()
    if fav:
        await session.delete(fav)
    await session.commit()


async def set_favorite(
    session: AsyncSession, *, teacher_id: int, store_id: int, on: bool
) -> None:
    await ensure_bound(session, teacher_id, store_id)
    fav = (
        await session.exec(
            select(TeacherStoreFavorite).where(
                TeacherStoreFavorite.teacher_id == teacher_id,
                TeacherStoreFavorite.store_id == store_id,
            )
        )
    ).first()
    if on and not fav:
        session.add(TeacherStoreFavorite(teacher_id=teacher_id, store_id=store_id))
    elif not on and fav:
        await session.delete(fav)
    await session.commit()


def teacher_public_dict(t: Teacher) -> dict:
    from app.services.teachers import chat_availability

    open_chat, reason = chat_availability(t)
    return {
        "id": t.id,
        "phone": t.phone,
        "name": t.name,
        "title": t.title,
        "avatar_url": t.avatar_url,
        "kind": t.kind,
        "bio": t.bio,
        "subjects": t.subjects,
        "grade": t.grade,
        "status": t.status,
        "featured": t.featured,
        "enabled": t.enabled,
        "chat_open": open_chat,
        "chat_disabled_reason": reason,
    }
