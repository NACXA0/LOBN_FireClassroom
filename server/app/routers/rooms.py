from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.schemas import RoomOut
from app.services import site_settings
from app.services.classroom import get_primary_room, list_enabled_rooms, room_public_dict
from app.services.site_settings import parse_durations

router = APIRouter(tags=["教室"])


@router.get("/api/classroom", response_model=RoomOut)
async def primary_classroom(session: AsyncSession = Depends(get_session)):
    """单教室主入口：含大门/里门状态。"""
    room = await get_primary_room(session)
    return room_public_dict(room)


@router.get("/api/booking-policy")
async def booking_policy(session: AsyncSession = Depends(get_session)):
    """小程序可读的预约策略（Cal 风格规则摘要）。"""
    row = await site_settings.get_or_create(session)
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
        "button_open_enabled": row.button_open_enabled,
        "require_face_to_open": row.require_face_to_open,
        "face_auto_open": row.face_auto_open,
    }


@router.get("/api/rooms", response_model=list[RoomOut])
async def list_rooms(session: AsyncSession = Depends(get_session)):
    """多教室列表（折叠备用）；多数部署只有一间。"""
    rooms = await list_enabled_rooms(session)
    return [room_public_dict(r) for r in rooms]
