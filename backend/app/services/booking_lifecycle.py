from __future__ import annotations

import time

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Booking


async def advance_booking_statuses(session: AsyncSession) -> dict[str, int]:
    """booked→active（到 start_ts）、active/booked→done（过 end_ts）。"""
    now = time.time()
    to_active = 0
    to_done = 0

    booked = await session.exec(
        select(Booking).where(
            Booking.status == "booked",
            Booking.start_ts <= now,
            Booking.end_ts > now,
        ).limit(200)
    )
    for b in booked.all():
        b.status = "active"
        to_active += 1

    ending = await session.exec(
        select(Booking).where(
            col(Booking.status).in_(["booked", "active"]),
            Booking.end_ts <= now,
        ).limit(200)
    )
    ending_list = list(ending.all())
    for b in ending_list:
        b.status = "done"
        to_done += 1

    if to_active or to_done:
        await session.flush()
        if ending_list:
            from app.services import attendance as attendance_svc

            for b in ending_list:
                await attendance_svc.settle_booking(session, b)
        await session.commit()
    return {"to_active": to_active, "to_done": to_done}
