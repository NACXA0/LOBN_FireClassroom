from __future__ import annotations

import base64
import time
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import FaceStaging, User


async def enroll(session: AsyncSession, user: User, file: UploadFile) -> FaceStaging:
    raw = await file.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(400, "图片过大，最大 2MB")
    ctype = (file.content_type or "").lower()
    if ctype not in ("image/jpeg", "image/png", "image/jpg"):
        raise HTTPException(400, "仅支持 JPEG/PNG")
    folder = settings.data_path() / "face_staging"
    folder.mkdir(parents=True, exist_ok=True)
    # 同一用户只保留最新 pending，避免堆积
    old = await session.exec(
        select(FaceStaging).where(FaceStaging.user_id == user.id, FaceStaging.status == "pending")
    )
    for row in old.all():
        row.status = "expired"
        p = Path(row.path)
        if p.exists():
            p.unlink(missing_ok=True)
    name = f"{user.id}_{uuid.uuid4().hex}.jpg"
    path = folder / name
    path.write_bytes(raw)
    if not path.resolve().is_relative_to(folder.resolve()):
        raise HTTPException(400, "非法路径")
    row = FaceStaging(
        user_id=user.id or 0,
        path=str(path),
        expires_at=time.time() + settings.face_staging_ttl_sec,
        status="pending",
    )
    user.face_status = "pending"
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def pending_list(session: AsyncSession) -> list[dict]:
    """批量上限，避免一次把大量图片 base64 灌进内存。"""
    now = time.time()
    limit = max(1, min(settings.face_pending_batch, 20))
    result = await session.exec(
        select(FaceStaging)
        .where(FaceStaging.status == "pending")
        .order_by(FaceStaging.id)
        .limit(limit)
    )
    items = []
    for row in result.all():
        if row.expires_at < now:
            row.status = "expired"
            Path(row.path).unlink(missing_ok=True)
            continue
        p = Path(row.path)
        if not p.exists():
            row.status = "expired"
            continue
        data = p.read_bytes()
        items.append(
            {
                "id": str(row.id),
                "user_id": str(row.user_id),
                "name": f"user_{row.user_id}",
                "image_base64": base64.b64encode(data).decode(),
            }
        )
    await session.commit()
    return items


async def complete(session: AsyncSession, staging_id: int, status: str) -> None:
    row = await session.get(FaceStaging, staging_id)
    if row is None:
        return
    row.status = status if status in ("accepted", "rejected") else "rejected"
    user = await session.get(User, row.user_id)
    if user:
        user.face_status = row.status
    p = Path(row.path)
    if p.exists():
        p.unlink(missing_ok=True)
    await session.commit()
