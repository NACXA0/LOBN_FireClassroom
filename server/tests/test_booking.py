import time

import pytest


async def _login(client):
    r = await client.post("/api/auth/wechat", json={"code": "u1"})
    return r.json()["access_token"]


@pytest.mark.asyncio
async def test_overlap_rejected(client):
    token = await _login(client)
    h = {"Authorization": f"Bearer {token}"}
    staff = (
        await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    ).json()["access_token"]
    await client.patch(
        "/api/admin/settings",
        headers={"Authorization": f"Bearer {staff}"},
        json={"min_notice_minutes": 0, "buffer_minutes": 0},
    )
    await client.post("/api/timecard/purchase", headers=h, json={"minutes": 120, "idempotency_key": "p1"})
    now = time.time() + 7200
    body = {"room_id": 1, "start_ts": now, "end_ts": now + 1800}
    r1 = await client.post("/api/bookings", headers=h, json=body)
    assert r1.status_code == 200, r1.text
    r2 = await client.post("/api/bookings", headers=h, json=body)
    assert r2.status_code == 409, r2.text
