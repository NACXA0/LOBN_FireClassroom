from __future__ import annotations

import json
import time

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Booking, PrintJob, Store, User
from app.services import site_settings as settings_svc
from app.services import stores as stores_svc
from app.services.site_settings import local_dt


async def enqueue(session: AsyncSession, *, user_id: int, booking_id: int) -> PrintJob:
    cfg = await settings_svc.get_or_create(session)
    booking = await session.get(Booking, booking_id)
    if booking is None or booking.user_id != user_id:
        raise HTTPException(404, "预约不存在")
    if booking.status not in ("booked", "active", "done"):
        raise HTTPException(400, "当前预约不可打印")
    store_id = await stores_svc.store_id_for_room(session, booking.room_id)
    store = await session.get(Store, store_id)
    if store is not None:
        if not store.printer_enabled:
            raise HTTPException(403, "本店打印未开放")
    elif not cfg.printer_enabled:
        raise HTTPException(403, "打印未开放")

    pending = await session.exec(
        select(PrintJob).where(
            PrintJob.booking_id == booking_id,
            PrintJob.status == "pending",
        )
    )
    old = pending.first()
    if old:
        return old

    user = await session.get(User, user_id)
    payload = {
        "booking_id": booking.id,
        "order_id": booking.order_id,
        "nickname": (user.nickname if user else "") or "学员",
        "start": local_dt(booking.start_ts).strftime("%Y-%m-%d %H:%M"),
        "end": local_dt(booking.end_ts).strftime("%H:%M"),
        "minutes": booking.minutes,
        "store_id": store_id,
    }
    job = PrintJob(
        booking_id=booking_id,
        user_id=user_id,
        store_id=store_id,
        payload=json.dumps(payload, ensure_ascii=False),
        status="pending",
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)
    return job


async def pending_jobs(session: AsyncSession, limit: int = 20, *, store_id: int | None = None) -> list[dict]:
    clauses = [PrintJob.status == "pending"]
    if store_id is not None:
        clauses.append(PrintJob.store_id == int(store_id))
    result = await session.exec(
        select(PrintJob)
        .where(*clauses)
        .order_by(PrintJob.id)
        .limit(max(1, min(limit, 50)))
    )
    items = []
    for row in result.all():
        try:
            payload = json.loads(row.payload or "{}")
        except json.JSONDecodeError:
            payload = {}
        items.append(
            {
                "job_id": row.id,
                "booking_id": row.booking_id,
                "user_id": row.user_id,
                "payload": payload,
                "created_at": row.created_at,
            }
        )
    return items


async def consume(session: AsyncSession, job_id: int, *, ok: bool = True) -> PrintJob:
    row = await session.get(PrintJob, job_id)
    if row is None:
        raise HTTPException(404, "打印任务不存在")
    if row.status != "pending":
        return row
    row.status = "consumed" if ok else "failed"
    row.consumed_at = time.time()
    await session.commit()
    await session.refresh(row)
    return row
