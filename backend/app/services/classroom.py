from __future__ import annotations

import time

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Room

GATE_STATUSES = {"disconnected", "unknown", "open", "closed", "fault"}
INNER_STATUSES = {"unknown", "open", "closed", "fault"}


def room_public_dict(room: Room) -> dict:
    return {
        "id": room.id or 0,
        "name": room.name,
        "enabled": room.enabled,
        "gate": {
            "connected": bool(room.gate_connected),
            "status": room.gate_status if room.gate_connected else "disconnected",
            "updated_at": room.gate_updated_at,
            "label": "大门",
            "note": "大门开启可能与本教室无关；前期未接线时显示未连接",
        },
        "inner": {
            "connected": True,
            "status": room.inner_status,
            "updated_at": room.inner_updated_at,
            "label": "里门",
            "note": "教室门；预约窗口内请求开门由总控执行",
        },
    }


async def get_primary_room(session: AsyncSession) -> Room:
    result = await session.exec(select(Room).where(Room.enabled == True).order_by(Room.id))  # noqa: E712
    room = result.first()
    if room is None:
        raise HTTPException(404, "教室未配置")
    return room


async def list_enabled_rooms(session: AsyncSession) -> list[Room]:
    result = await session.exec(select(Room).where(Room.enabled == True).order_by(Room.id))  # noqa: E712
    return list(result.all())


async def apply_door_status(
    session: AsyncSession,
    room: Room,
    *,
    gate_status: str | None = None,
    gate_connected: bool | None = None,
    inner_status: str | None = None,
) -> Room:
    now = time.time()
    if gate_connected is not None:
        room.gate_connected = gate_connected
        if not gate_connected:
            room.gate_status = "disconnected"
            room.gate_updated_at = now
    if gate_status is not None:
        if gate_status not in GATE_STATUSES:
            raise HTTPException(400, "非法大门状态")
        if not room.gate_connected and gate_status != "disconnected":
            raise HTTPException(400, "大门未连接，只能为 disconnected")
        room.gate_status = gate_status
        room.gate_updated_at = now
    if inner_status is not None:
        if inner_status not in INNER_STATUSES:
            raise HTTPException(400, "非法里门状态")
        room.inner_status = inner_status
        room.inner_updated_at = now
    await session.flush()
    return room
