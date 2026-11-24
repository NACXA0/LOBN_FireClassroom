from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.security.jwt_auth import current_user
from app.services import door_queue
from app.services.classroom import get_primary_room, room_public_dict

router = APIRouter(prefix="/api/door", tags=["请求开门"])


@router.get("/status")
async def door_status(session: AsyncSession = Depends(get_session)):
    room = await get_primary_room(session)
    return room_public_dict(room)


@router.post("/request")
async def request_open(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """学员请求开启里门：写入云端排队，总控拉取后脉冲。不返回门禁地址。"""
    room = await get_primary_room(session)
    result = await door_queue.enqueue_button_open(session, user, room.id or 1)
    doors = room_public_dict(room)
    return {**result, "doors": doors}
