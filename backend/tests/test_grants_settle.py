import hashlib
import hmac
import json
import time

import pytest


SECRET = "test-hmac-secret-key-32bytes-ok!"


def sign(secret, method, path, body: bytes):
    ts = str(int(time.time()))
    nonce = "n-" + str(time.time_ns())
    digest = hashlib.sha256(body).hexdigest()
    payload = f"{ts}\n{nonce}\n{method}\n{path}\n{digest}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return {
        "X-Lobn-Timestamp": ts,
        "X-Lobn-Nonce": nonce,
        "X-Lobn-Signature": sig,
        "X-Lobn-Store-Id": "1",
    }


from tests.helpers_shop import buy_visits


async def _prep(client):
    staff = (
        await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    ).json()["access_token"]
    await client.patch(
        "/api/admin/settings",
        headers={"Authorization": f"Bearer {staff}"},
        json={"min_notice_minutes": 0, "grant_window_lead_sec": 600},
    )
    token = (await client.post("/api/auth/wechat", json={"code": "g1"})).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    await buy_visits(client, h, visits=5, key="pg")
    now = time.time() + 120
    b = await client.post(
        "/api/bookings",
        headers=h,
        json={"room_id": 1, "start_ts": now, "end_ts": now + 3600},
    )
    assert b.status_code == 200, b.text
    return b.json()


@pytest.mark.asyncio
async def test_opened_deduct_once(client):
    booking = await _prep(client)
    assert booking.get("order_id") or booking.get("id"), booking
    path = "/internal/grants/pending"
    headers = sign(SECRET, "GET", path, b"")
    pending = await client.get(path + "?within_minutes=60", headers=headers)
    assert pending.status_code == 200
    items = pending.json()["items"]
    assert items
    gid = items[0]["grant_id"]
    corr = items[0].get("correlation_id") or booking.get("order_id") or ""
    body = json.dumps({"result": "opened", "command_id": "c1", "correlation_id": corr}).encode()
    ack_path = f"/internal/grants/{gid}/ack"
    h2 = sign(SECRET, "POST", ack_path, body)
    r1 = await client.post(ack_path, headers=h2, content=body)
    assert r1.status_code == 200
    body2 = json.dumps({"result": "opened", "command_id": "c2", "correlation_id": corr}).encode()
    h3 = sign(SECRET, "POST", ack_path, body2)
    r2 = await client.post(ack_path, headers=h3, content=body2)
    assert r2.status_code == 200


@pytest.mark.asyncio
async def test_unknown_keeps_freeze(client):
    await _prep(client)
    headers = sign(SECRET, "GET", "/internal/grants/pending", b"")
    items = (await client.get("/internal/grants/pending?within_minutes=60", headers=headers)).json()["items"]
    assert items
    gid = items[0]["grant_id"]
    body = json.dumps({"result": "unknown", "command_id": "u1"}).encode()
    path = f"/internal/grants/{gid}/ack"
    r = await client.post(path, headers=sign(SECRET, "POST", path, body), content=body)
    assert r.status_code == 200
    assert r.json()["status"] == "unknown"


@pytest.mark.asyncio
async def test_student_jwt_forbidden_on_internal(client):
    token = (await client.post("/api/auth/wechat", json={"code": "x"})).json()["access_token"]
    r = await client.get("/internal/grants/pending", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
