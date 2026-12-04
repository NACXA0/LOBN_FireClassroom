"""计划验收：策略拒绝、上海日界、心跳超时、开票、开门结果。"""

from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest


def _hmac_headers(secret: str, method: str, path: str, body: bytes = b"") -> dict:
    ts = str(int(time.time()))
    nonce = str(uuid.uuid4())
    digest = hashlib.sha256(body).hexdigest()
    payload = f"{ts}\n{nonce}\n{method.upper()}\n{path}\n{digest}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return {
        "X-Lobn-Timestamp": ts,
        "X-Lobn-Nonce": nonce,
        "X-Lobn-Signature": sig,
        "X-Lobn-Store-Id": "1",
    }


async def _staff(client):
    r = await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    return r.json()["access_token"]


async def _student(client, code: str):
    r = await client.post("/api/auth/wechat", json={"code": code})
    return r.json()["access_token"]


from tests.helpers_shop import buy_visits, store_path


async def _connect_gate(client, staff_h):
    await client.patch(
        store_path("/api/admin/rooms/1"),
        headers=staff_h,
        json={"gate_connected": True, "gate_status": "closed"},
    )


async def _relax(client, staff_h):
    await client.patch(
        "/api/admin/settings",
        headers=staff_h,
        json={
            "min_notice_minutes": 0,
            "cancel_min_notice_minutes": 0,
            "max_advance_days": 30,
            "allowed_durations": "30,60,90,120",
            "slot_minutes": 30,
            "weekday_mask": 127,
            "open_minute_start": 0,
            "open_minute_end": 1440,
            "booking_requires_confirm": False,
        },
    )


@pytest.mark.asyncio
async def test_booking_rejects_disallowed_duration(client):
    staff_h = {"Authorization": f"Bearer {await _staff(client)}"}
    stu_h = {"Authorization": f"Bearer {await _student(client, 'pol_dur')}"}
    await _relax(client, staff_h)
    await client.post(
        "/api/timecard/purchase",
        headers=stu_h,
        json={"minutes": 200, "idempotency_key": "pol-dur-buy"},
    )
    now = time.time()
    # 45 分钟不在 allowed_durations
    r = await client.post(
        "/api/bookings",
        headers=stu_h,
        json={"room_id": 1, "start_ts": now + 3600, "end_ts": now + 3600 + 45 * 60},
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_booking_rejects_date_override_closed(client):
    staff_h = {"Authorization": f"Bearer {await _staff(client)}"}
    stu_h = {"Authorization": f"Bearer {await _student(client, 'pol_ov')}"}
    await _relax(client, staff_h)
    tz = ZoneInfo("Asia/Shanghai")
    day = (datetime.now(tz) + timedelta(days=2)).strftime("%Y-%m-%d")
    ov = await client.post(
        store_path("/api/admin/date-overrides"),
        headers=staff_h,
        json={"day": day, "closed_all_day": True, "note": "test"},
    )
    assert ov.status_code == 200, ov.text
    await client.post(
        "/api/timecard/purchase",
        headers=stu_h,
        json={"minutes": 200, "idempotency_key": "pol-ov-buy"},
    )
    # 停约日中午
    start = datetime.strptime(day + " 12:00", "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    r = await client.post(
        "/api/bookings",
        headers=stu_h,
        json={
            "room_id": 1,
            "start_ts": start.timestamp(),
            "end_ts": start.timestamp() + 3600,
        },
    )
    assert r.status_code == 400
    assert "停约" in r.json().get("detail", "")


@pytest.mark.asyncio
async def test_shanghai_business_day_bounds(client):
    from app.services.site_settings import shanghai_day_bounds, shanghai_week_bounds

    day0, day1 = shanghai_day_bounds()
    assert day1 - day0 == 86400
    week0, week1 = shanghai_week_bounds()
    assert week1 - week0 == 7 * 86400
    # 周一 0 点
    assert datetime.fromtimestamp(week0, ZoneInfo("Asia/Shanghai")).weekday() == 0

    staff_h = {"Authorization": f"Bearer {await _staff(client)}"}
    biz = await client.get(store_path("/api/admin/business"), headers=staff_h)
    assert biz.status_code == 200
    data = biz.json()
    assert data["timezone"] == "Asia/Shanghai"
    assert "utilization_label" in data
    assert abs(data["day0"] - day0) < 2


@pytest.mark.asyncio
async def test_center_heartbeat_offline_after_2min(client):
    from app.config import settings

    staff_h = {"Authorization": f"Bearer {await _staff(client)}"}
    path = "/internal/center/heartbeat"
    body = b'{"door_adapter":"Mock","hot_persons":3,"version":"test"}'
    r = await client.post(path, headers=_hmac_headers(settings.hmac_cloud_secret, "POST", path, body), content=body)
    assert r.status_code == 200

    occ = await client.get(store_path("/api/admin/occupancy"), headers=staff_h)
    assert occ.status_code == 200
    assert occ.json()["center_online"] is True

    # 直接把心跳改成 3 分钟前
    from app.db import session_factory
    from app.models import CenterHeartbeat

    factory = session_factory()
    async with factory() as session:
        row = await session.get(CenterHeartbeat, 1)
        assert row is not None
        row.ts = time.time() - 181
        await session.commit()

    occ2 = await client.get(store_path("/api/admin/occupancy"), headers=staff_h)
    assert occ2.json()["center_online"] is False

    health = await client.get("/api/admin/ops/health", headers=staff_h)
    assert health.json()["center_online"] is False


@pytest.mark.asyncio
async def test_door_request_get_and_consume_result(client):
    from app.config import settings

    staff_h = {"Authorization": f"Bearer {await _staff(client)}"}
    stu_h = {"Authorization": f"Bearer {await _student(client, 'door_res')}"}
    await _relax(client, staff_h)
    await _connect_gate(client, staff_h)
    await buy_visits(client, stu_h, visits=5, key="door-res-buy")
    now = time.time()
    book = await client.post(
        "/api/bookings",
        headers=stu_h,
        json={"room_id": 1, "start_ts": now + 60, "end_ts": now + 60 + 1800},
    )
    assert book.status_code == 200, book.text

    req = await client.post("/api/door/request", headers=stu_h, json={"target": "gate"})
    assert req.json()["accepted"] is True
    rid = req.json()["request_id"]

    got = await client.get(f"/api/door/requests/{rid}", headers=stu_h)
    assert got.status_code == 200
    assert got.json()["status"] == "pending"
    assert got.json()["label"] == "已请求"

    # 他人不可读
    other = {"Authorization": f"Bearer {await _student(client, 'door_other')}"}
    deny = await client.get(f"/api/door/requests/{rid}", headers=other)
    assert deny.status_code == 404

    path = f"/internal/door/requests/{rid}/consume"
    body = b'{"result":"opened","command_id":"cmd1","passage_people":2,"passage_strangers":1}'
    c = await client.post(path, headers=_hmac_headers(settings.hmac_cloud_secret, "POST", path, body), content=body)
    assert c.status_code == 200

    got2 = await client.get(f"/api/door/requests/{rid}", headers=stu_h)
    assert got2.json()["status"] == "consumed"
    assert got2.json()["result"] == "opened"
    assert got2.json()["label"] == "已开"
    assert got2.json()["passage_people"] == 2


@pytest.mark.asyncio
async def test_invoice_request_and_mark(client):
    staff_h = {"Authorization": f"Bearer {await _staff(client)}"}
    stu_h = {"Authorization": f"Bearer {await _student(client, 'inv1')}"}
    await _relax(client, staff_h)
    await buy_visits(client, stu_h, visits=3, key="inv-buy")
    now = time.time()
    book = await client.post(
        "/api/bookings",
        headers=stu_h,
        json={"room_id": 1, "start_ts": now + 3600, "end_ts": now + 7200},
    )
    assert book.status_code == 200
    order_id = book.json()["order_id"]

    inv = await client.post(
        "/api/bookings/invoice",
        headers=stu_h,
        json={"order_id": order_id, "title": "测试公司", "tax_no": "123", "email": ""},
    )
    assert inv.status_code == 200, inv.text
    invoice_id = inv.json()["id"]

    dup = await client.post(
        "/api/bookings/invoice",
        headers=stu_h,
        json={"order_id": order_id, "title": "测试公司"},
    )
    assert dup.status_code == 409

    patch = await client.patch(
        store_path(f"/api/admin/invoices/{invoice_id}"),
        headers=staff_h,
        json={"status": "issued", "note": "ok"},
    )
    assert patch.status_code == 200
    assert patch.json()["status"] == "issued"


@pytest.mark.asyncio
async def test_booking_lifecycle_active_done():
    from app.db import session_factory
    from app.models import Booking
    from app.services.booking_lifecycle import advance_booking_statuses

    factory = session_factory()
    async with factory() as session:
        now = time.time()
        b = Booking(
            user_id=1,
            room_id=1,
            start_ts=now - 10,
            end_ts=now + 600,
            status="booked",
            order_id=f"life_{uuid.uuid4().hex[:8]}",
            minutes=10,
        )
        session.add(b)
        await session.commit()
        await session.refresh(b)
        bid = b.id

        life = await advance_booking_statuses(session)
        assert life["to_active"] >= 1
        row = await session.get(Booking, bid)
        assert row is not None
        assert row.status == "active"

        row.end_ts = now - 1
        await session.commit()
        life2 = await advance_booking_statuses(session)
        assert life2["to_done"] >= 1
        row2 = await session.get(Booking, bid)
        assert row2 is not None
        assert row2.status == "done"
