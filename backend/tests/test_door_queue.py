import hashlib
import hmac
import time
import uuid

import pytest

from tests.helpers_shop import buy_visits, store_path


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


async def _relax_booking_rules(client, staff_h):
    await client.patch(
        "/api/admin/settings",
        headers=staff_h,
        json={
            "min_notice_minutes": 0,
            "cancel_min_notice_minutes": 0,
            "grant_window_lead_sec": 600,
            "require_face_to_open": False,
            "button_open_enabled": True,
        },
    )


async def _connect_gate(client, staff_h):
    await client.patch(
        store_path("/api/admin/rooms/1"),
        headers=staff_h,
        json={"gate_connected": True, "gate_status": "closed"},
    )
    # 里门默认识别-only；测例需要点按开门时打开 tap
    await client.patch(
        store_path("/api/admin/stores/1"),
        headers=staff_h,
        json={"inner_tap": True, "inner_sense": True, "inner_op": "or"},
    )


@pytest.mark.asyncio
async def test_button_open_queues_request(client):
    from app.config import settings

    stu_h = {"Authorization": f"Bearer {await _student(client, 'door_q')}"}
    staff_h = {"Authorization": f"Bearer {await _staff(client)}"}
    await _relax_booking_rules(client, staff_h)
    await _connect_gate(client, staff_h)

    await buy_visits(client, stu_h, visits=5, key="door-q-purchase")
    now = time.time()
    book = await client.post(
        "/api/bookings",
        headers=stu_h,
        json={"room_id": 1, "start_ts": now + 120, "end_ts": now + 120 + 1800},
    )
    assert book.status_code == 200, book.text

    # 大门未连时拒绝
    await client.patch(
        store_path("/api/admin/rooms/1"),
        headers=staff_h,
        json={"gate_connected": False},
    )
    denied = await client.post("/api/door/request", headers=stu_h, json={"target": "gate"})
    assert denied.json()["accepted"] is False
    assert "大门未连接" in denied.json()["reason"]

    await _connect_gate(client, staff_h)

    permit = await client.get("/api/door/permit", headers=stu_h)
    assert permit.status_code == 200
    assert permit.json()["allowed"] is True
    assert permit.json()["window_end"]

    req = await client.post("/api/door/request", headers=stu_h, json={"target": "gate"})
    assert req.status_code == 200
    body = req.json()
    assert body["accepted"] is True
    assert body["target"] == "gate"
    assert body["grant_id"]
    assert body.get("request_id")
    assert body.get("window_end")

    inner = await client.post("/api/door/request", headers=stu_h, json={"target": "inner"})
    assert inner.status_code == 200
    assert inner.json()["accepted"] is True
    assert inner.json()["target"] == "inner"

    path = "/internal/door/requests/pending"
    pending = await client.get(path, headers=_hmac_headers(settings.hmac_cloud_secret, "GET", path))
    assert pending.status_code == 200
    items = pending.json()["items"]
    assert any(i["grant_id"] == body["grant_id"] and i.get("target") == "gate" for i in items)
    assert any(i.get("target") == "inner" for i in items)

    rid = body["request_id"]
    cpath = f"/internal/door/requests/{rid}/consume"
    cbody = b'{"result":"opened"}'
    consumed = await client.post(
        cpath,
        headers=_hmac_headers(settings.hmac_cloud_secret, "POST", cpath, cbody),
        content=cbody,
    )
    assert consumed.status_code == 200
    assert consumed.json()["status"] == "consumed"


@pytest.mark.asyncio
async def test_require_face_blocks_button(client):
    stu_h = {"Authorization": f"Bearer {await _student(client, 'face_req')}"}
    staff_h = {"Authorization": f"Bearer {await _staff(client)}"}
    await _relax_booking_rules(client, staff_h)
    await _connect_gate(client, staff_h)
    # 店级 AND：点按前门须有识别目击
    await client.patch(
        store_path("/api/admin/stores/1"),
        headers=staff_h,
        json={"gate_tap": True, "gate_sense": True, "gate_op": "and"},
    )
    await buy_visits(client, stu_h, visits=3, key="face-req-purchase")
    now = time.time()
    book = await client.post(
        "/api/bookings",
        headers=stu_h,
        json={"room_id": 1, "start_ts": now + 120, "end_ts": now + 120 + 1800},
    )
    assert book.status_code == 200, book.text

    req = await client.post("/api/door/request", headers=stu_h, json={"target": "gate"})
    assert req.status_code == 200
    assert req.json()["accepted"] is False
    assert "识别" in req.json()["reason"]

    await client.patch(
        store_path("/api/admin/stores/1"),
        headers=staff_h,
        json={"gate_tap": True, "gate_sense": False, "gate_op": "or"},
    )


@pytest.mark.asyncio
async def test_settings_and_ops(client):
    from app.config import settings

    staff_h = {"Authorization": f"Bearer {await _staff(client)}"}
    g = await client.get("/api/admin/settings", headers=staff_h)
    assert g.status_code == 200
    assert g.json()["button_open_enabled"] is True
    assert "slot_minutes" in g.json()

    p = await client.patch(
        "/api/admin/settings",
        headers=staff_h,
        json={"grant_window_lead_sec": 300, "min_notice_minutes": 15},
    )
    assert p.status_code == 200
    assert p.json()["min_notice_minutes"] == 15

    # 内部 settings 的 face_auto_open 由店级门策略合成（内门 sense）
    await client.patch(
        store_path("/api/admin/stores/1"),
        headers=staff_h,
        json={"inner_sense": False, "gate_sense": False},
    )
    path = "/internal/settings"
    internal = await client.get(path, headers=_hmac_headers(settings.hmac_cloud_secret, "GET", path))
    assert internal.status_code == 200
    assert internal.json()["face_auto_open"] is False
    assert "door_policy" in internal.json()

    health = await client.get("/api/admin/ops/health", headers=staff_h)
    assert health.status_code == 200
    assert health.json()["ok"] is True

    backup = await client.post("/api/admin/ops/backup", headers=staff_h)
    assert backup.status_code == 200
    assert backup.json()["ok"] is True

    biz = await client.get(store_path("/api/admin/business"), headers=staff_h)
    assert biz.status_code == 200
    assert "week_bookings" in biz.json()

    await client.patch(
        "/api/admin/settings",
        headers=staff_h,
        json={"grant_window_lead_sec": 600, "min_notice_minutes": 0},
    )
    await client.patch(
        store_path("/api/admin/stores/1"),
        headers=staff_h,
        json={"inner_sense": True, "gate_sense": False},
    )
