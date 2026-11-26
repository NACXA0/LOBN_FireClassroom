from __future__ import annotations

import json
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
    "pir_assist_enabled",
    "button_assist_enabled",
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
    "wecom_webhook",
    "display_name",
    "welcome_message",
    "invoice_title",
    "invoice_tax_no",
    "emergency_phone",
    "default_shift_capacity",
    "pending_confirm_ttl_sec",
    "wifi_ssid",
    "wifi_password",
    "wifi_connect_enabled",
    "service_phones",
    "printer_enabled",
    "rank_enabled",
    "points_enabled",
    "points_per_hour",
    "session_valid_hours",
    "address",
    "address_short",
    "latitude",
    "longitude",
    "service_qr_url",
    "guide_body",
    "features_version",
    "refund_auto_enabled",
    "refund_fee_percent",
    "updated_at",
)


def parse_service_phones(raw: str | None) -> list[dict]:
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    out: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        phone = str(item.get("phone") or "").strip()
        if not phone:
            continue
        out.append({"label": str(item.get("label") or "客服").strip() or "客服", "phone": phone})
    return out


def parse_guide_body(raw: str | None) -> list[dict]:
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    out: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        body = str(item.get("body") or "").strip()
        if not title:
            continue
        image_url = str(item.get("image_url") or "").strip()
        try:
            lat = float(item.get("latitude") or 0)
        except (TypeError, ValueError):
            lat = 0.0
        try:
            lng = float(item.get("longitude") or 0)
        except (TypeError, ValueError):
            lng = 0.0
        location_name = str(item.get("location_name") or title).strip()
        out.append(
            {
                "title": title,
                "body": body,
                "image_url": image_url,
                "latitude": lat,
                "longitude": lng,
                "location_name": location_name,
                "has_location": abs(lat) > 1e-6 or abs(lng) > 1e-6,
            }
        )
    return out


def short_address(row: SiteSettings) -> str:
    short = (row.address_short or "").strip()
    if short:
        return short
    full = (row.address or "").strip()
    if not full:
        return (row.display_name or "消防教室").strip() or "消防教室"
    return full if len(full) <= 12 else full[:12] + "…"


def stores_public(row: SiteSettings) -> list[dict]:
    """本轮单门店列表，供切换页展示。"""
    try:
        lat = float(row.latitude or 0)
    except (TypeError, ValueError):
        lat = 0.0
    try:
        lng = float(row.longitude or 0)
    except (TypeError, ValueError):
        lng = 0.0
    return [
        {
            "id": 1,
            "name": row.display_name or "消防教室",
            "address": (row.address or "").strip(),
            "address_short": short_address(row),
            "latitude": lat,
            "longitude": lng,
            "has_location": abs(lat) > 1e-6 or abs(lng) > 1e-6,
            "service_qr_url": (row.service_qr_url or "").strip(),
            "current": True,
        }
    ]


def features_public(row: SiteSettings) -> dict:
    """小程序公开能力：开关关则整块消失。含教室 Wi-Fi 密码。"""
    phones = parse_service_phones(row.service_phones)
    ssid = (row.wifi_ssid or "").strip()
    return {
        "display_name": row.display_name or "消防教室",
        "emergency_phone": row.emergency_phone or "",
        "address": (row.address or "").strip(),
        "address_short": short_address(row),
        "latitude": float(row.latitude or 0),
        "longitude": float(row.longitude or 0),
        "service_qr_url": (row.service_qr_url or "").strip(),
        "wifi": {
            "ssid": ssid,
            "password": (row.wifi_password or "") if ssid else "",
            "connect_enabled": bool(row.wifi_connect_enabled and ssid),
            "show": bool(ssid),
        },
        "service": {
            "phones": phones,
            "show": bool(phones),
        },
        "printer_enabled": bool(row.printer_enabled),
        "rank_enabled": bool(row.rank_enabled),
        "points_enabled": bool(row.points_enabled),
        "points_per_hour": max(0, int(row.points_per_hour or 0)),
        "session_valid_hours": max(0, int(row.session_valid_hours or 0)),
        "guide": parse_guide_body(row.guide_body),
        "features_version": int(row.features_version or 1),
        "updated_at": row.updated_at,
    }


def shanghai_day_bounds(ts: float | None = None) -> tuple[float, float]:
    """Asia/Shanghai 今日 0 点 → 次日 0 点（epoch）。"""
    dt = local_dt(ts)
    day0 = datetime(dt.year, dt.month, dt.day, tzinfo=TZ)
    from datetime import timedelta

    day1 = day0 + timedelta(days=1)
    return day0.timestamp(), day1.timestamp()


def shanghai_week_bounds(ts: float | None = None) -> tuple[float, float]:
    """Asia/Shanghai 本周一 0 点 → 下周一 0 点。"""
    from datetime import timedelta

    dt = local_dt(ts)
    monday = datetime(dt.year, dt.month, dt.day, tzinfo=TZ) - timedelta(days=dt.weekday())
    next_monday = monday + timedelta(days=7)
    return monday.timestamp(), next_monday.timestamp()


_SETTINGS_PUBLIC_KEY = "sitesettings:public"
_SETTINGS_TTL = 30.0


async def get_or_create(session: AsyncSession) -> SiteSettings:
    # 始终从当前 session 取行，避免缓存 ORM 实例导致 DetachedInstanceError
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


async def cached_public_dict(session: AsyncSession) -> dict:
    from app.services.ttl_cache import cache

    hit = cache.get(_SETTINGS_PUBLIC_KEY)
    if isinstance(hit, dict):
        return hit
    row = await get_or_create(session)
    payload = public_dict(row)
    cache.set(_SETTINGS_PUBLIC_KEY, payload, _SETTINGS_TTL)
    return payload


def invalidate_settings_cache() -> None:
    from app.services.ttl_cache import cache

    cache.delete(_SETTINGS_PUBLIC_KEY)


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
    data = {k: getattr(row, k) for k in _PUBLIC_KEYS}
    data["pay_simulate"] = bool(settings.simulate_payment)
    data["pay_configured"] = bool(settings.wechat_pay_configured())
    return data
