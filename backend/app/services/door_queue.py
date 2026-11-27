from __future__ import annotations

import time

from fastapi import HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import DoorOpenRequest, Grant, Room, Store, User
from app.services import door_policy as door_pol
from app.services import site_settings as settings_svc
from app.services import stores as stores_svc


async def enqueue_button_open(
    session: AsyncSession,
    user: User,
    room_id: int,
    *,
    target: str = "gate",
    store: Store | None = None,
) -> dict:
    """学员按钮开门：按门策略校验后写入排队，由总控拉取执行。"""
    tgt = target if target in ("gate", "inner") else "gate"
    if store is None:
        store = await stores_svc.get_store(
            session, await stores_svc.store_id_for_room(session, room_id)
        )
    cfg_door = door_pol.door_cfg(store, tgt)
    if not cfg_door["exists"]:
        return {"accepted": False, "reason": "本店未配置此门", "target": tgt}
    if not cfg_door["tap"]:
        return {"accepted": False, "reason": "此门不支持点按开门", "target": tgt}

    site = await settings_svc.get_or_create(session)
    if not settings_svc.within_open_hours(site):
        return {"accepted": False, "reason": "当前不在教室开放时段", "target": tgt}

    room = await session.get(Room, room_id)
    if room is None:
        return {"accepted": False, "reason": "教室不存在", "target": tgt}
    if tgt == "gate" and not room.gate_connected:
        return {"accepted": False, "reason": "大门未连接", "target": tgt}

    if cfg_door["and_mode"]:
        hit = await door_pol.recent_sighting(
            session, store_id=store.id or 1, target=tgt, user_id=user.id or 0
        )
        if hit is None:
            return {"accepted": False, "reason": "门口未识别到你", "target": tgt}

    now = time.time()
    result = await session.exec(
        select(Grant).where(
            Grant.user_id == user.id,
            Grant.room_id == room_id,
            col(Grant.status).in_(["pending", "opened"]),
            Grant.window_start <= now,
            Grant.window_end >= now,
        )
    )
    grant = result.first()
    if grant is None:
        return {"accepted": False, "reason": "当前没有有效预约或授权", "target": tgt}

    old = await session.exec(
        select(DoorOpenRequest).where(
            DoorOpenRequest.grant_id == grant.grant_id,
            DoorOpenRequest.status == "pending",
            DoorOpenRequest.target == tgt,
        )
    )
    for row in old.all():
        row.status = "cancelled"

    req = DoorOpenRequest(
        grant_id=grant.grant_id,
        user_id=user.id or 0,
        room_id=room_id,
        target=tgt,
        status="pending",
    )
    session.add(req)
    await session.commit()
    await session.refresh(req)
    label = "大门" if tgt == "gate" else "里门"
    return {
        "accepted": True,
        "target": tgt,
        "grant_id": grant.grant_id,
        "request_id": req.id,
        "window_start": grant.window_start,
        "window_end": grant.window_end,
        "message": f"正在开{label}",
    }


async def current_permit(
    session: AsyncSession, user: User, room_id: int
) -> dict:
    """学员当前开门许可（可缓存至 window_end；真正开门仍须 POST）。"""
    now = time.time()
    result = await session.exec(
        select(Grant).where(
            Grant.user_id == user.id,
            Grant.room_id == room_id,
            col(Grant.status).in_(["pending", "opened"]),
            Grant.window_start <= now,
            Grant.window_end >= now,
        )
    )
    grant = result.first()
    if grant is None:
        return {"allowed": False, "grant_id": None, "window_start": None, "window_end": None}
    return {
        "allowed": True,
        "grant_id": grant.grant_id,
        "window_start": grant.window_start,
        "window_end": grant.window_end,
    }


async def enqueue_staff_open(
    session: AsyncSession,
    room_id: int,
    *,
    target: str = "gate",
    actor: str = "",
) -> dict:
    """店员远程开门：写入排队，由总控拉取；不依赖学员预约。"""
    tgt = target if target in ("gate", "inner") else "gate"
    room = await session.get(Room, room_id)
    if room is None:
        raise HTTPException(404, "教室不存在")
    if tgt == "gate" and not room.gate_connected:
        return {"accepted": False, "reason": "大门未连接", "target": tgt}

    old = await session.exec(
        select(DoorOpenRequest).where(
            DoorOpenRequest.room_id == room_id,
            DoorOpenRequest.status == "pending",
            DoorOpenRequest.target == tgt,
        )
    )
    for row in old.all():
        if (row.grant_id or "").startswith("staff:"):
            row.status = "cancelled"

    req = DoorOpenRequest(
        grant_id=f"staff:{int(time.time())}:{tgt}",
        user_id=0,
        room_id=room_id,
        target=tgt,
        status="pending",
    )
    session.add(req)
    await session.commit()
    await session.refresh(req)
    label = "大门" if tgt == "gate" else "里门"
    return {
        "accepted": True,
        "target": tgt,
        "request_id": req.id,
        "grant_id": req.grant_id,
        "message": f"已下发{label}开门（{actor or '店员'}），等待总控执行",
    }


async def pending_requests(
    session: AsyncSession,
    limit: int = 20,
    *,
    room_id: int | None = None,
) -> list[dict]:
    now = time.time()
    scan_clauses = [DoorOpenRequest.status == "pending"]
    if room_id is not None:
        scan_clauses.append(DoorOpenRequest.room_id == int(room_id))
    pending = await session.exec(select(DoorOpenRequest).where(*scan_clauses).limit(200))
    dirty = False
    for req in pending.all():
        gid = req.grant_id or ""
        if gid.startswith("staff:"):
            if req.created_at and now - float(req.created_at) > 120:
                req.status = "expired"
                dirty = True
            continue
        grant = await session.get(Grant, req.grant_id)
        if grant is None or grant.window_end < now:
            req.status = "expired"
            dirty = True
    if dirty:
        await session.commit()

    list_clauses = [DoorOpenRequest.status == "pending"]
    if room_id is not None:
        list_clauses.append(DoorOpenRequest.room_id == int(room_id))
    result = await session.exec(
        select(DoorOpenRequest)
        .where(*list_clauses)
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
                "target": row.target or "gate",
                "created_at": row.created_at,
            }
        )
    return items


async def consume_request(
    session: AsyncSession,
    request_id: int,
    *,
    result: str = "",
    command_id: str = "",
    passage_people: int = 0,
    passage_strangers: int = 0,
) -> DoorOpenRequest:
    row = await session.get(DoorOpenRequest, request_id)
    if row is None:
        raise HTTPException(404, "开门请求不存在")
    if row.status != "pending":
        return row
    row.status = "consumed"
    row.consumed_at = time.time()
    if result in ("opened", "denied", "unknown"):
        row.result = result
    if command_id:
        row.command_id = command_id
    if passage_people:
        row.passage_people = int(passage_people)
    if passage_strangers:
        row.passage_strangers = int(passage_strangers)
    await session.commit()
    await session.refresh(row)
    return row


async def get_request_for_user(
    session: AsyncSession, request_id: int, user_id: int
) -> DoorOpenRequest:
    row = await session.get(DoorOpenRequest, request_id)
    if row is None or row.user_id != user_id:
        raise HTTPException(404, "开门请求不存在")
    return row


def request_public_dict(row: DoorOpenRequest) -> dict:
    label = "已请求"
    if row.status == "consumed":
        if row.result == "opened":
            label = "已开"
        elif row.result == "denied":
            label = "被拒绝"
        else:
            label = "总控未响应" if row.result in ("", "unknown") else row.result
    elif row.status == "expired":
        label = "总控未响应"
    elif row.status == "cancelled":
        label = "已取消"
    return {
        "request_id": row.id,
        "grant_id": row.grant_id,
        "target": row.target or "gate",
        "status": row.status,
        "result": row.result or "",
        "label": label,
        "command_id": row.command_id or "",
        "passage_people": row.passage_people,
        "passage_strangers": row.passage_strangers,
        "created_at": row.created_at,
        "consumed_at": row.consumed_at,
    }
