from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import Booking, InvoiceRequest, User
from app.schemas import BookingCreate, BookingOut, InvoiceCreateBody
from app.security.jwt_auth import current_user
from app.services import site_settings
from app.services.booking import cancel_booking, create_booking

router = APIRouter(prefix="/api/bookings", tags=["预约"])


@router.post("", response_model=BookingOut)
async def create(body: BookingCreate, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    from app.services import stores as stores_svc

    keys = [k for k in (body.accepted_subscribe_keys or []) if k in ("booking_confirm", "class_soon")]
    room_id = body.room_id
    if body.store_id:
        store, room = await stores_svc.get_store_room(session, body.store_id)
        room_id = room.id or store.room_id
    b = await create_booking(
        session,
        user.id or 0,
        room_id,
        body.start_ts,
        body.end_ts,
        accepted_subscribe_keys=keys,
    )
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


@router.post("/invoice")
async def request_invoice(
    body: InvoiceCreateBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """学员对已预约/已完成订单提交开票申请。"""
    result = await session.exec(
        select(Booking).where(Booking.order_id == body.order_id, Booking.user_id == user.id)
    )
    booking = result.first()
    if booking is None:
        raise HTTPException(404, "订单不存在")
    if booking.status not in ("booked", "active", "done"):
        raise HTTPException(400, "当前订单状态不可开票")
    existing = await session.exec(
        select(InvoiceRequest).where(
            InvoiceRequest.order_id == body.order_id,
            col(InvoiceRequest.status).in_(["requested", "issued"]),
        )
    )
    if existing.first():
        raise HTTPException(409, "该订单已有开票申请")
    cfg = await site_settings.get_or_create(session)
    title = body.title.strip() or cfg.invoice_title
    tax_no = body.tax_no.strip() or cfg.invoice_tax_no
    if not title:
        raise HTTPException(400, "请填写发票抬头")
    row = InvoiceRequest(
        order_id=body.order_id,
        user_id=user.id or 0,
        title=title,
        tax_no=tax_no,
        email=body.email.strip(),
        status="requested",
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return {
        "id": row.id,
        "order_id": row.order_id,
        "status": row.status,
        "title": row.title,
        "tax_no": row.tax_no,
        "created_at": row.created_at,
    }
