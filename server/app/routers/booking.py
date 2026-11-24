from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import Booking, User
from app.schemas import BookingCreate, BookingOut
from app.security.jwt_auth import current_user
from app.services.booking import cancel_booking, create_booking

router = APIRouter(prefix="/api/bookings", tags=["预约"])


@router.post("", response_model=BookingOut)
async def create(body: BookingCreate, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    b = await create_booking(session, user.id or 0, body.room_id, body.start_ts, body.end_ts)
    return BookingOut(
        id=b.id or 0,
        room_id=b.room_id,
        start_ts=b.start_ts,
        end_ts=b.end_ts,
        status=b.status,
        order_id=b.order_id,
        minutes=b.minutes,
    )


@router.get("", response_model=list[BookingOut])
async def list_mine(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    result = await session.exec(select(Booking).where(Booking.user_id == user.id).order_by(Booking.start_ts.desc()))
    return [
        BookingOut(
            id=b.id or 0,
            room_id=b.room_id,
            start_ts=b.start_ts,
            end_ts=b.end_ts,
            status=b.status,
            order_id=b.order_id,
            minutes=b.minutes,
        )
        for b in result.all()
    ]


@router.delete("/{booking_id}", response_model=BookingOut)
async def cancel(booking_id: int, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    b = await cancel_booking(session, user.id or 0, booking_id)
    return BookingOut(
        id=b.id or 0,
        room_id=b.room_id,
        start_ts=b.start_ts,
        end_ts=b.end_ts,
        status=b.status,
        order_id=b.order_id,
        minutes=b.minutes,
    )
