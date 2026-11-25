from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.schemas import DoorRequestBody
from app.security.jwt_auth import current_user
from app.services import door_queue
from app.services import stores as stores_svc

router = APIRouter(prefix="/api/door", tags=["请求开门"])


@router.get("/status")
async def door_status(
    store_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    return await stores_svc.door_payload(session, store_id)


@router.get("/permit")
async def door_permit(
    store_id: int | None = Query(default=None),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """当前是否有有效开门许可。小程序可缓存至 window_end，弱网先读缓存再刷新。"""
    store, room = await stores_svc.get_store_room(session, store_id)
    data = await door_queue.current_permit(session, user, room.id or 1)
    data["store_id"] = store.id
    return data


@router.post("/request")
async def request_open(
    body: DoorRequestBody | None = None,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """学员请求开门：target=gate|inner，缺省大门。写入云端排队，总控拉取后脉冲。"""
    store_id = body.store_id if body else None
    store, room = await stores_svc.get_store_room(session, store_id)
    target = (body.target if body else "gate") or "gate"
    if target == "gate" and not store.has_gate:
        target = "inner" if store.has_inner else "gate"
    if target == "inner" and not store.has_inner:
        target = "gate" if store.has_gate else "inner"
    result = await door_queue.enqueue_button_open(
        session, user, room.id or 1, target=target
    )
    doors = await stores_svc.door_payload(session, store.id)
    return {**result, "doors": doors, "store_id": store.id}


@router.get("/requests/{request_id}")
async def get_door_request(
    request_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """学员查询本人开门请求结果。"""
    row = await door_queue.get_request_for_user(session, request_id, user.id or 0)
    return door_queue.request_public_dict(row)
