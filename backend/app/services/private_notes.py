"""店员私人备注：仅作者可见。"""

from __future__ import annotations

import time

from sqlalchemy import UniqueConstraint  # noqa: F401
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import StaffPrivateNote
from app.security.staff_auth import StaffPrincipal

MAX_BODY = 2000
SUBJECTS = frozenset({"user", "teacher", "staff"})


def author_key(staff: StaffPrincipal) -> str:
    if staff.phone:
        return f"phone:{staff.phone}"
    if staff.openid:
        return f"openid:{staff.openid}"
    if staff.legacy:
        return "legacy:admin"
    if staff.account_id is not None:
        return f"aid:{staff.account_id}"
    return f"actor:{staff.actor}"


async def get_note(
    session: AsyncSession, staff: StaffPrincipal, subject_type: str, subject_id: int
) -> StaffPrivateNote | None:
    if subject_type not in SUBJECTS:
        return None
    key = author_key(staff)
    return (
        await session.exec(
            select(StaffPrivateNote).where(
                StaffPrivateNote.author_key == key,
                StaffPrivateNote.subject_type == subject_type,
                StaffPrivateNote.subject_id == subject_id,
            )
        )
    ).first()


async def upsert_note(
    session: AsyncSession,
    staff: StaffPrincipal,
    subject_type: str,
    subject_id: int,
    body: str,
) -> StaffPrivateNote:
    if subject_type not in SUBJECTS:
        raise ValueError("invalid subject")
    text = (body or "")[:MAX_BODY]
    key = author_key(staff)
    row = await get_note(session, staff, subject_type, subject_id)
    if row is None:
        row = StaffPrivateNote(
            author_key=key,
            subject_type=subject_type,
            subject_id=int(subject_id),
            body=text,
        )
        session.add(row)
    else:
        row.body = text
        row.updated_at = time.time()
    await session.commit()
    await session.refresh(row)
    return row


async def flagged_ids(
    session: AsyncSession,
    staff: StaffPrincipal,
    subject_type: str,
    subject_ids: list[int],
) -> set[int]:
    if not subject_ids or subject_type not in SUBJECTS:
        return set()
    key = author_key(staff)
    rows = (
        await session.exec(
            select(StaffPrivateNote.subject_id).where(
                StaffPrivateNote.author_key == key,
                StaffPrivateNote.subject_type == subject_type,
                col(StaffPrivateNote.subject_id).in_(subject_ids),
                StaffPrivateNote.body != "",
            )
        )
    ).all()
    return {int(x) for x in rows}
