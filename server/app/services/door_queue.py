from __future__ import annotations

import time

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import DoorOpenRequest, Grant, User
from app.services import site_settings as settings_svc


async def enqueue_button_open(session: AsyncSession, user: User, room_id: int) -> dict:
    """学员按钮开门：校验策略后写入排队，由总控拉取执行。"""
    cfg = await settings_svc.get_or_create(session)
    if not cfg.button_open_enabled:
        return {"accepted": False, "reason": "按钮开门已关闭，请使用人脸或联系店员"}
    if not settings_svc.within_open_hours(cfg):
        return {"accepted": False, "reason": "当前不在教室开放时段"}
    if cfg.require_face_to_open and user.face_status != "accepted":
        return {"accepted": False, "reason": "需先录入人脸后才能开门"}

    now = time.time()
    result = await session.exec(
        select(Grant).where(
            Grant.user_id == user.id,
            Grant.room_id == room_id,
            Grant.status.in_(["pending", "opened"]),
            Grant.window_start <= now,
            Grant.window_end >= now,
        )
    )
    grant = result.first()
    if grant is None:
        return {"accepted": False, "reason": "当前没有有效预约或授权"}

    # 同一授权只保留一条 pending，避免连点堆积
    old = await session.exec(
        select(DoorOpenRequest).where(
            DoorOpenRequest.grant_id == grant.grant_id,
            DoorOpenRequest.status == "pending",
        )
    )
    for row in old.all():
        row.status = "cancelled"

    req = DoorOpenRequest(
        grant_id=grant.grant_id,
        user_id=user.id or 0,
        room_id=room_id,
        status="pending",
    )
    session.add(req)
    await session.commit()
    await session.refresh(req)
    return {
        "accepted": True,
        "target": "inner",
        "grant_id": grant.grant_id,
        "request_id": req.id,
        "message": "已记录里门开门请求，由办公室总控执行，请稍候",
    }


async def pending_requests(session: AsyncSession, limit: int = 20) -> list[dict]:
    now = time.time()
    # 过期窗口的请求标 expired
    pending = await session.exec(
        select(DoorOpenRequest).where(DoorOpenRequest.status == "pending").limit(200)
    )
    dirty = False
    for req in pending.all():
        grant = await session.get(Grant, req.grant_id)
        if grant is None or grant.window_end < now:
            req.status = "expired"
            dirty = True
    if dirty:
        await session.commit()

    result = await session.exec(
        select(DoorOpenRequest)
        .where(DoorOpenRequest.status == "pending")
        .order_by(DoorOpenRequest.id)
        .limit(max(1, min(limit, 50)))
    )
    items = []
    for row in result.all():
        items.append(
            {
                "request_id": row.id,
                "grant_id": row.grant_id,
                "user_id": str(row.user_id),
                "room_id": str(row.room_id),
                "created_at": row.created_at,
            }
        )
    return items


async def consume_request(session: AsyncSession, request_id: int) -> DoorOpenRequest:
    row = await session.get(DoorOpenRequest, request_id)
    if row is None:
        raise HTTPException(404, "开门请求不存在")
    if row.status != "pending":
        return row
    row.status = "consumed"
    row.consumed_at = time.time()
    await session.commit()
    await session.refresh(row)
    return row
