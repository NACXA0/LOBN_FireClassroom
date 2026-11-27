"""教师课件：存储目录 + 短时签发。"""

from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import Handout, HandoutBlock, HandoutFavorite, HandoutPublish
from app.services import teacher_bind

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_BLOCKS = 30
MAX_IMAGES = 10
ALLOWED_EXT = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
SIGN_TTL = 300


def _handout_root() -> Path:
    p = settings.data_path() / "handouts"
    p.mkdir(parents=True, exist_ok=True)
    return p


def default_retain_until(now: float | None = None) -> float:
    return (now or time.time()) + 7 * 86400


async def create_handout(session: AsyncSession, *, teacher_id: int, title: str) -> Handout:
    now = time.time()
    row = Handout(
        teacher_id=teacher_id,
        title=(title or "未命名课件").strip()[:80] or "未命名课件",
        retain_until=default_retain_until(now),
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def set_retain(
    session: AsyncSession, *, handout_id: int, teacher_id: int, retain_until: float
) -> Handout:
    row = await session.get(Handout, handout_id)
    if not row or row.teacher_id != teacher_id:
        raise HTTPException(404, "课件不存在")
    row.retain_until = float(retain_until)  # 0 = 长期
    row.updated_at = time.time()
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def add_text_block(
    session: AsyncSession, *, handout_id: int, teacher_id: int, text: str
) -> HandoutBlock:
    row = await _owned(session, handout_id, teacher_id)
    await _check_block_limit(session, handout_id)
    n = await _next_order(session, handout_id)
    b = HandoutBlock(
        handout_id=handout_id, kind="text", text_body=(text or "")[:8000], sort_order=n
    )
    session.add(b)
    row.updated_at = time.time()
    session.add(row)
    await session.commit()
    await session.refresh(b)
    return b


async def add_upload_block(
    session: AsyncSession,
    *,
    handout_id: int,
    teacher_id: int,
    file: UploadFile,
) -> HandoutBlock:
    row = await _owned(session, handout_id, teacher_id)
    await _check_block_limit(session, handout_id)
    name = file.filename or "file"
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "文件类型不支持")
    data = await file.read()
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(400, "单文件不超过 20MB")
    kind = "image" if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif"} else "file"
    if kind == "image":
        imgs = (
            await session.exec(
                select(HandoutBlock).where(
                    HandoutBlock.handout_id == handout_id, HandoutBlock.kind == "image"
                )
            )
        ).all()
        if len(imgs) >= MAX_IMAGES:
            raise HTTPException(400, "图片最多 10 张")
    digest = hashlib.sha256(data).hexdigest()
    rel = f"{teacher_id}/{digest}{ext}"
    dest = _handout_root() / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        dest.write_bytes(data)
    n = await _next_order(session, handout_id)
    b = HandoutBlock(
        handout_id=handout_id,
        kind=kind,
        file_key=rel,
        file_name=name[:120],
        mime=file.content_type or "",
        sha256=digest,
        sort_order=n,
    )
    session.add(b)
    row.updated_at = time.time()
    session.add(row)
    await session.commit()
    await session.refresh(b)
    return b


async def publish(
    session: AsyncSession,
    *,
    handout_id: int,
    teacher_id: int,
    store_id: int,
    start_ts: float,
    end_ts: float,
    visibility: str,
) -> HandoutPublish:
    row = await _owned(session, handout_id, teacher_id)
    await teacher_bind.ensure_bound(session, teacher_id, store_id)
    if visibility not in ("lobby", "onsite", "qr"):
        raise HTTPException(400, "可见范围无效")
    if row.retain_until == 0 and visibility == "lobby":
        raise HTTPException(400, "长期课件不能上课件入口")
    if end_ts <= start_ts:
        raise HTTPException(400, "时段无效")
    if row.retain_until > 0 and end_ts > row.retain_until:
        raise HTTPException(400, "发布不能超过留存到期")
    if visibility == "lobby" and (end_ts - start_ts) > 7 * 86400 + 1:
        raise HTTPException(400, "课件入口发布最长 7 天")
    token = ""
    if visibility == "qr":
        token = hashlib.sha256(f"{handout_id}:{store_id}:{start_ts}:{time.time()}".encode()).hexdigest()[
            :24
        ]
    pub = HandoutPublish(
        handout_id=handout_id,
        store_id=store_id,
        start_ts=start_ts,
        end_ts=end_ts,
        visibility=visibility,
        qr_token=token,
    )
    session.add(pub)
    await session.commit()
    await session.refresh(pub)
    return pub


def sign_file_url(file_key: str, *, exp: int | None = None) -> str:
    expires = int(exp or (time.time() + SIGN_TTL))
    payload = f"{file_key}:{expires}"
    sig = hmac.new(
        (settings.jwt_secret or "lobn").encode(), payload.encode(), hashlib.sha256
    ).hexdigest()[:32]
    return f"/api/handouts/file?key={file_key}&exp={expires}&sig={sig}"


def verify_file_sig(file_key: str, exp: int, sig: str) -> bool:
    if exp < time.time():
        return False
    payload = f"{file_key}:{exp}"
    expect = hmac.new(
        (settings.jwt_secret or "lobn").encode(), payload.encode(), hashlib.sha256
    ).hexdigest()[:32]
    return hmac.compare_digest(expect, sig or "")


def resolve_file_path(file_key: str) -> Path:
    # 防路径穿越
    safe = Path(file_key)
    if ".." in safe.parts:
        raise HTTPException(400, "无效路径")
    path = _handout_root() / safe
    if not path.is_file():
        raise HTTPException(404, "文件不存在")
    return path


async def list_teacher_handouts(session: AsyncSession, teacher_id: int) -> list[Handout]:
    return list(
        (
            await session.exec(
                select(Handout)
                .where(Handout.teacher_id == teacher_id)
                .order_by(Handout.updated_at.desc())
            )
        ).all()
    )


async def list_visible_for_user(
    session: AsyncSession,
    *,
    store_id: int,
    user_id: int,
    onsite: bool,
) -> list[Handout]:
    now = time.time()
    pubs = (
        await session.exec(
            select(HandoutPublish).where(
                HandoutPublish.store_id == store_id,
                HandoutPublish.start_ts <= now,
                HandoutPublish.end_ts >= now,
                col(HandoutPublish.visibility).in_(["lobby", "onsite"]),
            )
        )
    ).all()
    out: list[Handout] = []
    seen: set[int] = set()
    for p in pubs:
        if p.visibility == "onsite" and not onsite:
            continue
        h = await session.get(Handout, p.handout_id)
        if not h:
            continue
        if h.retain_until > 0 and h.retain_until < now:
            continue
        if h.id in seen:
            continue
        seen.add(int(h.id or 0))
        out.append(h)
    out.sort(key=lambda x: x.updated_at, reverse=True)
    return out


async def toggle_favorite(
    session: AsyncSession, *, owner_kind: str, owner_id: int, handout_id: int, on: bool
) -> None:
    fav = (
        await session.exec(
            select(HandoutFavorite).where(
                HandoutFavorite.owner_kind == owner_kind,
                HandoutFavorite.owner_id == owner_id,
                HandoutFavorite.handout_id == handout_id,
            )
        )
    ).first()
    if on and not fav:
        session.add(
            HandoutFavorite(owner_kind=owner_kind, owner_id=owner_id, handout_id=handout_id)
        )
    elif not on and fav:
        await session.delete(fav)
    await session.commit()


def handout_list_item(h: Handout, *, favorited: bool = False) -> dict:
    return {
        "id": h.id,
        "title": h.title,
        "retain_until": h.retain_until,
        "updated_at": h.updated_at,
        "created_at": h.created_at,
        "favorited": favorited,
        "expired": bool(h.retain_until > 0 and h.retain_until < time.time()),
    }


async def _owned(session: AsyncSession, handout_id: int, teacher_id: int) -> Handout:
    row = await session.get(Handout, handout_id)
    if not row or row.teacher_id != teacher_id:
        raise HTTPException(404, "课件不存在")
    return row


async def _next_order(session: AsyncSession, handout_id: int) -> int:
    rows = (
        await session.exec(select(HandoutBlock).where(HandoutBlock.handout_id == handout_id))
    ).all()
    return (max((b.sort_order for b in rows), default=-1) + 1)


async def _check_block_limit(session: AsyncSession, handout_id: int) -> None:
    rows = (
        await session.exec(select(HandoutBlock).where(HandoutBlock.handout_id == handout_id))
    ).all()
    if len(rows) >= MAX_BLOCKS:
        raise HTTPException(400, "内容块最多 30 个")
