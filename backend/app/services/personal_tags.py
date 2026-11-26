"""店员个人标签：仅作者可见；可自定义文案与颜色。"""

from __future__ import annotations

from fastapi import HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import StaffPersonalTag, StaffPersonalTagLink
from app.security.staff_auth import StaffPrincipal
from app.services.private_notes import author_key

SUBJECTS = frozenset(
    {"user", "teacher", "staff", "order", "product", "campaign", "invoice", "store"}
)
MAX_LABEL = 24
DEFAULT_COLORS = (
    "#1a6b5c",
    "#c45c26",
    "#3b5bdb",
    "#9c36b5",
    "#e67700",
    "#087f5b",
    "#c92a2a",
    "#495057",
)


def _public_tag(row: StaffPersonalTag) -> dict:
    return {
        "id": row.id,
        "label": row.label,
        "color": row.color,
        "created_at": row.created_at,
    }


async def list_tags(session: AsyncSession, staff: StaffPrincipal) -> list[dict]:
    key = author_key(staff)
    rows = list(
        (
            await session.exec(
                select(StaffPersonalTag)
                .where(StaffPersonalTag.author_key == key)
                .order_by(StaffPersonalTag.id.desc())
            )
        ).all()
    )
    return [_public_tag(r) for r in rows]


async def create_tag(
    session: AsyncSession, staff: StaffPrincipal, *, label: str, color: str
) -> dict:
    text = (label or "").strip()[:MAX_LABEL]
    if not text:
        raise HTTPException(400, "标签文案不能为空")
    c = (color or "").strip() or DEFAULT_COLORS[0]
    if not c.startswith("#") or len(c) not in (4, 7):
        raise HTTPException(400, "颜色格式无效")
    key = author_key(staff)
    row = StaffPersonalTag(author_key=key, label=text, color=c)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return _public_tag(row)


async def update_tag(
    session: AsyncSession,
    staff: StaffPrincipal,
    tag_id: int,
    *,
    label: str | None = None,
    color: str | None = None,
) -> dict:
    key = author_key(staff)
    row = await session.get(StaffPersonalTag, tag_id)
    if row is None or row.author_key != key:
        raise HTTPException(404, "标签不存在")
    if label is not None:
        text = label.strip()[:MAX_LABEL]
        if not text:
            raise HTTPException(400, "标签文案不能为空")
        row.label = text
    if color is not None:
        c = color.strip()
        if not c.startswith("#") or len(c) not in (4, 7):
            raise HTTPException(400, "颜色格式无效")
        row.color = c
    await session.commit()
    await session.refresh(row)
    return _public_tag(row)


async def delete_tag(session: AsyncSession, staff: StaffPrincipal, tag_id: int) -> None:
    key = author_key(staff)
    row = await session.get(StaffPersonalTag, tag_id)
    if row is None or row.author_key != key:
        raise HTTPException(404, "标签不存在")
    links = list(
        (
            await session.exec(
                select(StaffPersonalTagLink).where(StaffPersonalTagLink.tag_id == tag_id)
            )
        ).all()
    )
    for link in links:
        await session.delete(link)
    await session.delete(row)
    await session.commit()


async def links_for_subject(
    session: AsyncSession, staff: StaffPrincipal, subject_type: str, subject_id: int
) -> list[dict]:
    if subject_type not in SUBJECTS:
        raise HTTPException(400, "不支持的对象类型")
    key = author_key(staff)
    links = list(
        (
            await session.exec(
                select(StaffPersonalTagLink).where(
                    StaffPersonalTagLink.author_key == key,
                    StaffPersonalTagLink.subject_type == subject_type,
                    StaffPersonalTagLink.subject_id == int(subject_id),
                )
            )
        ).all()
    )
    if not links:
        return []
    tag_ids = [int(l.tag_id) for l in links]
    tags = list(
        (
            await session.exec(
                select(StaffPersonalTag).where(
                    StaffPersonalTag.author_key == key,
                    col(StaffPersonalTag.id).in_(tag_ids),
                )
            )
        ).all()
    )
    by_id = {int(t.id or 0): t for t in tags}
    out = []
    for link in links:
        t = by_id.get(int(link.tag_id))
        if t:
            out.append(_public_tag(t))
    return out


async def set_links(
    session: AsyncSession,
    staff: StaffPrincipal,
    subject_type: str,
    subject_id: int,
    tag_ids: list[int],
) -> list[dict]:
    if subject_type not in SUBJECTS:
        raise HTTPException(400, "不支持的对象类型")
    key = author_key(staff)
    uniq = []
    seen = set()
    for tid in tag_ids:
        i = int(tid)
        if i in seen:
            continue
        seen.add(i)
        uniq.append(i)
    if len(uniq) > 20:
        raise HTTPException(400, "单对象最多 20 个标签")

    if uniq:
        owned = list(
            (
                await session.exec(
                    select(StaffPersonalTag).where(
                        StaffPersonalTag.author_key == key,
                        col(StaffPersonalTag.id).in_(uniq),
                    )
                )
            ).all()
        )
        if len(owned) != len(uniq):
            raise HTTPException(400, "含有无效标签")

    existing = list(
        (
            await session.exec(
                select(StaffPersonalTagLink).where(
                    StaffPersonalTagLink.author_key == key,
                    StaffPersonalTagLink.subject_type == subject_type,
                    StaffPersonalTagLink.subject_id == int(subject_id),
                )
            )
        ).all()
    )
    keep = set(uniq)
    for link in existing:
        if link.tag_id not in keep:
            await session.delete(link)
    have = {int(l.tag_id) for l in existing}
    for tid in uniq:
        if tid not in have:
            session.add(
                StaffPersonalTagLink(
                    author_key=key,
                    tag_id=tid,
                    subject_type=subject_type,
                    subject_id=int(subject_id),
                )
            )
    await session.commit()
    return await links_for_subject(session, staff, subject_type, subject_id)


async def batch_links(
    session: AsyncSession,
    staff: StaffPrincipal,
    subject_type: str,
    subject_ids: list[int],
) -> dict[int, list[dict]]:
    if subject_type not in SUBJECTS or not subject_ids:
        return {}
    key = author_key(staff)
    ids = [int(x) for x in subject_ids][:200]
    links = list(
        (
            await session.exec(
                select(StaffPersonalTagLink).where(
                    StaffPersonalTagLink.author_key == key,
                    StaffPersonalTagLink.subject_type == subject_type,
                    col(StaffPersonalTagLink.subject_id).in_(ids),
                )
            )
        ).all()
    )
    out: dict[int, list[dict]] = {i: [] for i in ids}
    if not links:
        return out
    tag_ids = list({int(l.tag_id) for l in links})
    tags = list(
        (
            await session.exec(
                select(StaffPersonalTag).where(
                    StaffPersonalTag.author_key == key,
                    col(StaffPersonalTag.id).in_(tag_ids),
                )
            )
        ).all()
    )
    by_id = {int(t.id or 0): t for t in tags}
    for link in links:
        t = by_id.get(int(link.tag_id))
        if t:
            out.setdefault(int(link.subject_id), []).append(_public_tag(t))
    return out
