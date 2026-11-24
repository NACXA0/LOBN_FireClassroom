from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.schemas import RoomOut
from app.services.classroom import get_primary_room, list_enabled_rooms, room_public_dict

router = APIRouter(tags=["教室"])


@router.get("/api/classroom", response_model=RoomOut)
async def primary_classroom(session: AsyncSession = Depends(get_session)):
    """单教室主入口：含大门/里门状态。"""
    room = await get_primary_room(session)
    return room_public_dict(room)


@router.get("/api/rooms", response_model=list[RoomOut])
async def list_rooms(session: AsyncSession = Depends(get_session)):
    """多教室列表（折叠备用）；多数部署只有一间。"""
    rooms = await list_enabled_rooms(session)
    return [room_public_dict(r) for r in rooms]
