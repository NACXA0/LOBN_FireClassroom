from __future__ import annotations

import time
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import SiteSettings

TZ = ZoneInfo(settings.timezone)

_PUBLIC_KEYS = (
    "button_open_enabled",
    "face_auto_open",
    "require_face_to_open",
    "grant_window_lead_sec",
    "open_minute_start",
    "open_minute_end",
    "weekday_mask",
    "slot_minutes",
    "min_notice_minutes",
    "max_advance_days",
    "buffer_minutes",
    "max_bookings_per_day",
    "cancel_min_notice_minutes",
    "booking_requires_confirm",
    "allowed_durations",
    "notify_before_minutes",
    "wecom_notify_bookings",
    "display_name",
    "welcome_message",
    "invoice_title",
    "invoice_tax_no",
    "updated_at",
)


async def get_or_create(session: AsyncSession) -> SiteSettings:
    row = await session.get(SiteSettings, 1)
    if row is None:
        row = SiteSettings(
            id=1,
            grant_window_lead_sec=settings.grant_window_lead_sec,
            display_name=settings.default_room_name,
        )
        session.add(row)
        await session.commit()
        await session.refresh(row)
    return row


def local_dt(ts: float | None = None) -> datetime:
    return datetime.fromtimestamp(time.time() if ts is None else ts, TZ)


def within_open_hours(row: SiteSettings, now: float | None = None) -> bool:
    start = max(0, min(1440, int(row.open_minute_start)))
    end = max(0, min(1440, int(row.open_minute_end)))
    if start == 0 and end >= 1440:
        pass  # 全天时段，仍看星期
    else:
        minute = local_dt(now).hour * 60 + local_dt(now).minute
        if start < end:
            if not (start <= minute < end):
                return False
        elif start > end:
            if not (minute >= start or minute < end):
                return False
    return weekday_open(row, now)


def weekday_open(row: SiteSettings, now: float | None = None) -> bool:
    """Python weekday: Mon=0 … Sun=6，与 weekday_mask bit 对齐。"""
    mask = int(row.weekday_mask) & 0x7F
    if mask == 0x7F:
        return True
    wd = local_dt(now).weekday()
    return bool(mask & (1 << wd))


def parse_durations(row: SiteSettings) -> list[int]:
    out: list[int] = []
    for part in (row.allowed_durations or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            m = int(part)
        except ValueError:
            continue
        if 1 <= m <= 24 * 60:
            out.append(m)
    return out or [30, 60, 90, 120]


def public_dict(row: SiteSettings) -> dict:
    return {k: getattr(row, k) for k in _PUBLIC_KEYS}
