"""教室页聚合：现场、本场、价格、签到、唯一冲动卡。"""

from __future__ import annotations

import time

from fastapi import HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Attendance, Booking, CenterHeartbeat, Product
from app.services import site_settings as settings_svc
from app.services import stores as stores_svc
from app.services import teachers as teachers_svc
from app.services.site_settings import local_dt

OCCUPANCY_PROMO_MIN = 4
HEARTBEAT_STALE_SEC = 180
IMPULSE_REMAIN_SEC = 15 * 60


def _day_bounds(ts: float) -> tuple[float, float]:
    loc = local_dt(ts)
    start = loc.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start.timestamp() + 86400
    return start.timestamp(), end


async def _today_booking(session: AsyncSession, user_id: int, room_id: int) -> Booking | None:
    day0, day1 = _day_bounds(time.time())
    rows = list(
        (
            await session.exec(
                select(Booking)
                .where(
                    Booking.user_id == user_id,
                    Booking.room_id == room_id,
                    col(Booking.status).in_(["booked", "active", "done"]),
                    Booking.start_ts < day1,
                    Booking.end_ts > day0,
                )
                .order_by(Booking.start_ts.desc())
            )
        ).all()
    )
    # 优先进行中，再即将开始，再已结束
    now = time.time()
    active = [b for b in rows if b.start_ts <= now <= b.end_ts]
    if active:
        return active[0]
    upcoming = [b for b in rows if b.start_ts > now]
    if upcoming:
        return min(upcoming, key=lambda b: b.start_ts)
    past = [b for b in rows if b.end_ts < now]
    return max(past, key=lambda b: b.end_ts) if past else None


async def _attendance_for(session: AsyncSession, booking_id: int) -> Attendance | None:
    return (
        await session.exec(select(Attendance).where(Attendance.booking_id == booking_id))
    ).first()


async def _price_block(session: AsyncSession) -> dict:
    products = list(
        (
            await session.exec(
                select(Product)
                .where(Product.enabled == True)  # noqa: E712
                .order_by(Product.sort_order, Product.id)
            )
        ).all()
    )
    if not products:
        return {"price_fen": None, "title": "", "product_id": None, "list_price_fen": None}
    # 优先次卡；否则取最便宜
    packs = [p for p in products if p.kind == "session_pack"]
    pick = min(packs or products, key=lambda p: p.price_fen)
    # 单次锚：若有 visit_count>1 的次卡，折算单价作参考不伪造划线；无原价字段则不划线
    return {
        "price_fen": pick.price_fen,
        "title": pick.title,
        "product_id": pick.id,
        "kind": pick.kind,
        "list_price_fen": None,
        "per_visit_fen": int(pick.price_fen / pick.visit_count) if pick.visit_count > 1 else None,
    }


def _impulse(
    booking: Booking | None,
    checked_in: bool,
    price: dict,
) -> dict | None:
    if booking is None:
        return None
    now = time.time()
    remain = booking.end_ts - now
    # 加时卡：剩余约 15 分钟内且仍在场
    if 0 < remain <= IMPULSE_REMAIN_SEC and checked_in:
        save = None
        if price.get("list_price_fen") and price.get("price_fen"):
            if price["list_price_fen"] > price["price_fen"]:
                save = price["list_price_fen"] - price["price_fen"]
        label = "加时"
        if price.get("price_fen") is not None:
            label = f"加时 ¥{price['price_fen'] / 100:.0f}"
            if save:
                label = f"加时，省 ¥{save / 100:.0f}"
        return {
            "kind": "extend",
            "title": f"本场还剩 {max(1, int(remain / 60))} 分钟",
            "cta": label,
            "product_id": price.get("product_id"),
            "price_fen": price.get("price_fen"),
            "save_fen": save,
        }
    # 签到后加购
    if checked_in and booking.start_ts <= now <= booking.end_ts:
        save = None
        cta = "续 1 小时"
        if price.get("price_fen") is not None:
            cta = f"续 1 小时"
            if price.get("list_price_fen") and price["list_price_fen"] > price["price_fen"]:
                save = price["list_price_fen"] - price["price_fen"]
                cta = f"续 1 小时，省 ¥{save / 100:.0f}"
        return {
            "kind": "addon",
            "title": "这节状态不错",
            "cta": cta,
            "product_id": price.get("product_id"),
            "price_fen": price.get("price_fen"),
            "save_fen": save,
        }
    # 离场锁价
    if now > booking.end_ts and checked_in:
        return {
            "kind": "lock_next",
            "title": "锁定下周同一时段同价",
            "cta": "锁定下周",
            "product_id": price.get("product_id"),
            "price_fen": price.get("price_fen"),
            "save_fen": None,
        }
    return None


async def classroom_now(
    session: AsyncSession,
    *,
    user_id: int | None,
    store_id: int | None,
) -> dict:
    store = await stores_svc.get_store(session, store_id)
    cfg = await settings_svc.get_or_create(session)
    sid = store.id or 1
    room_id = store.room_id
    door = await stores_svc.door_payload(session, sid)
    board = await teachers_svc.board(session, store_id=sid)
    features = stores_svc.features_for_store(store, cfg)

    hb = await session.get(CenterHeartbeat, sid)
    now = time.time()
    hb_fresh = bool(hb and hb.ts and (now - hb.ts) <= HEARTBEAT_STALE_SEC)
    booked_now = 0
    if board.get("next"):
        # 当前占用：今天进行中场次的 booked
        for item in board.get("today") or []:
            if item.get("start_ts", 0) <= now <= item.get("end_ts", 0):
                booked_now = int(item.get("booked") or 0)
                break
    if hb_fresh:
        people = int(hb.hot_persons or 0)
        people_source = "heartbeat"
        people_label = f"在场 {people} 人"
    else:
        people = booked_now
        people_source = "booking"
        people_label = f"按预约 {people} 人"

    wifi_on = bool(features.get("wifi") and features["wifi"].get("show"))
    facilities = [
        {
            "key": "gate",
            "label": "大门",
            "status": (door.get("gate") or {}).get("status") or "unknown",
        },
        {
            "key": "inner",
            "label": "里门",
            "status": (door.get("inner") or {}).get("status") or "unknown",
        },
        {
            "key": "wifi",
            "label": "Wi-Fi",
            "status": "open" if wifi_on else "closed",
        },
    ]

    booking_out = None
    checked_in = False
    can_check_in = False
    booking = None
    if user_id:
        booking = await _today_booking(session, user_id, room_id)
        if booking:
            att = await _attendance_for(session, booking.id or 0)
            checked_in = bool(att and att.started_at)
            in_window = booking.start_ts <= now <= booking.end_ts
            can_check_in = in_window and not checked_in and booking.status in (
                "booked",
                "active",
            )
            booking_out = {
                "id": booking.id,
                "start_ts": booking.start_ts,
                "end_ts": booking.end_ts,
                "status": booking.status,
                "checked_in": checked_in,
                "remain_sec": max(0, int(booking.end_ts - now)) if in_window else 0,
            }

    price = await _price_block(session)
    impulse = None
    primary = None
    if user_id and booking:
        if can_check_in:
            primary = {"kind": "check_in", "cta": "签到", "booking_id": booking.id}
        else:
            impulse = _impulse(booking, checked_in, price)
            if impulse:
                primary = {
                    "kind": impulse["kind"],
                    "cta": impulse["cta"],
                    "product_id": impulse.get("product_id"),
                    "booking_id": booking.id,
                }

    promo_people = people if people >= OCCUPANCY_PROMO_MIN else None

    phones = []
    svc = features.get("service") or {}
    if svc.get("show"):
        phones = list(svc.get("phones") or [])
    emergency = (features.get("emergency_phone") or store.emergency_phone or "").strip()

    return {
        "store_id": sid,
        "on_site": board.get("on_site") or [],
        "next": board.get("next"),
        "facilities": facilities,
        "people": people,
        "people_source": people_source,
        "people_label": people_label,
        "promo_people": promo_people,
        "booking": booking_out,
        "price": price,
        "impulse": impulse,
        "primary": primary,
        "can_check_in": can_check_in,
        "checked_in": checked_in,
        "help_phones": phones,
        "emergency_phone": emergency,
        "server_now": now,
    }


async def check_in(
    session: AsyncSession,
    *,
    user_id: int,
    booking_id: int | None,
    store_id: int | None,
) -> dict:
    store = await stores_svc.get_store(session, store_id)
    booking = None
    if booking_id:
        booking = await session.get(Booking, booking_id)
        if booking is None or booking.user_id != user_id:
            raise HTTPException(404, "预约不存在")
    else:
        booking = await _today_booking(session, user_id, store.room_id)
    if booking is None:
        raise HTTPException(400, "今日没有可签到的预约")
    now = time.time()
    if not (booking.start_ts <= now <= booking.end_ts):
        raise HTTPException(400, "当前不在预约时段")
    if booking.status not in ("booked", "active"):
        raise HTTPException(400, "预约状态不可签到")
    att = await _attendance_for(session, booking.id or 0)
    if att and att.started_at:
        return {"ok": True, "already": True, "booking_id": booking.id, "started_at": att.started_at}
    if att is None:
        att = Attendance(
            user_id=user_id,
            booking_id=booking.id or 0,
            grant_id="",
            started_at=now,
        )
        session.add(att)
    else:
        att.started_at = now
    if booking.status == "booked":
        booking.status = "active"
    await session.commit()
    return {"ok": True, "already": False, "booking_id": booking.id, "started_at": now}
