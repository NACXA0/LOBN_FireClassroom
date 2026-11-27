from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlmodel.ext.asyncio.session import AsyncSession

import time

from app.db import get_session
from app.models import User
from app.schemas import ClassroomCheckInBody, RoomOut
from app.security.jwt_auth import current_user, current_user_optional
from app.services import date_overrides, site_settings
from app.services import stores as stores_svc
from app.services import classroom_now as classroom_now_svc
from app.services.classroom import list_enabled_rooms, room_public_dict
from app.services.date_overrides import day_str
from app.services.outbox import public_subscribe_tmpl_ids, subscribe_tmpl_ids
from app.services.site_settings import parse_durations

router = APIRouter(tags=["教室"])


@router.get("/api/classroom")
async def primary_classroom(
    store_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    """当前门店教室：含大门/里门状态。"""
    return await stores_svc.door_payload(session, store_id)


@router.get("/api/classroom/now")
async def classroom_now(
    store_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    user: User | None = Depends(current_user_optional),
):
    """教室页聚合：现场、本场、价格、唯一冲动卡。"""
    return await classroom_now_svc.classroom_now(
        session, user_id=user.id if user else None, store_id=store_id
    )


@router.post("/api/classroom/check-in")
async def classroom_check_in(
    body: ClassroomCheckInBody,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    return await classroom_now_svc.check_in(
        session,
        user_id=user.id or 0,
        booking_id=body.booking_id,
        store_id=body.store_id,
    )


@router.get("/api/booking-policy")
async def booking_policy(session: AsyncSession = Depends(get_session)):
    """小程序可读的预约策略（Cal 风格规则摘要）。"""
    row = await site_settings.get_or_create(session)
    today = day_str(time.time())
    overrides = await date_overrides.list_upcoming(session, today, limit=60)
    return {
        "display_name": row.display_name,
        "welcome_message": row.welcome_message,
        "slot_minutes": row.slot_minutes,
        "min_notice_minutes": row.min_notice_minutes,
        "max_advance_days": row.max_advance_days,
        "buffer_minutes": row.buffer_minutes,
        "max_bookings_per_day": row.max_bookings_per_day,
        "cancel_min_notice_minutes": row.cancel_min_notice_minutes,
        "booking_requires_confirm": row.booking_requires_confirm,
        "allowed_durations": parse_durations(row),
        "open_minute_start": row.open_minute_start,
        "open_minute_end": row.open_minute_end,
        "weekday_mask": row.weekday_mask,
        "button_open_enabled": row.button_open_enabled,  # 兼容旧客户端；权威在门店 door_policy
        "require_face_to_open": False,
        "face_auto_open": row.face_auto_open,
        "date_overrides": [date_overrides.override_public(o) for o in overrides],
        "server_now": time.time(),
        "timezone": "Asia/Shanghai",
        "today": today,
        "emergency_phone": row.emergency_phone or "",
        "subscribe_tmpl_ids": public_subscribe_tmpl_ids(),
        "subscribe_tmpl_keys": {
            k: bool(v) for k, v in subscribe_tmpl_ids().items()
        },
    }


@router.get("/api/rooms", response_model=list[RoomOut])
async def list_rooms(session: AsyncSession = Depends(get_session)):
    """多教室列表（折叠备用）；多数部署只有一间。"""
    rooms = await list_enabled_rooms(session)
    return [room_public_dict(r) for r in rooms]
