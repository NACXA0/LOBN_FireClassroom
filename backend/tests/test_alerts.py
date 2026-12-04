"""告警收件箱：幂等推送、店员确认、总控回拉。"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid

import pytest


def _sign(secret: str, method: str, path: str, body: bytes) -> dict[str, str]:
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
        "Content-Type": "application/json",
    }


@pytest.mark.asyncio
async def test_alert_upsert_idempotent_and_ack_pull(client):
    secret = "test-hmac-secret-key-32bytes-ok!"
    alert_id = str(uuid.uuid4())
    body = {
        "schema": "alert.v1",
        "alert_id": alert_id,
        "code": "pir_periodic",
        "severity": "warning",
        "source": "center",
        "sensor": "pir",
        "summary": "周期误报已抑制",
        "state": "suppressed",
        "handled_by": "center",
        "detail": {},
        "ts": time.time(),
    }
    raw = json.dumps(body, ensure_ascii=False).encode()
    headers = _sign(secret, "POST", "/internal/alerts", raw)
    r1 = await client.post("/internal/alerts", content=raw, headers=headers)
    assert r1.status_code == 200
    r2 = await client.post(
        "/internal/alerts",
        content=raw,
        headers=_sign(secret, "POST", "/internal/alerts", raw),
    )
    assert r2.status_code == 200
    assert r2.json()["alert_id"] == alert_id

    staff = (
        await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    ).json()["access_token"]
    from tests.helpers_shop import store_path

    ack = await client.post(
        store_path(f"/api/admin/alerts/{alert_id}/ack"),
        headers={"Authorization": f"Bearer {staff}"},
        json={"state": "acked", "note": "确认日光误报", "reenable_sensor": ""},
    )
    assert ack.status_code == 200
    assert ack.json()["state"] == "acked"
    assert ack.json()["handled_by"] == "admin"

    pending = await client.get(
        "/internal/alerts/pending-acks",
        headers=_sign(secret, "GET", "/internal/alerts/pending-acks", b""),
    )
    assert pending.status_code == 200
    items = pending.json()["items"]
    assert any(i["alert_id"] == alert_id and i["state"] == "acked" for i in items)

    pulled = await client.post(
        f"/internal/alerts/{alert_id}/pulled",
        content=b"{}",
        headers=_sign(secret, "POST", f"/internal/alerts/{alert_id}/pulled", b"{}"),
    )
    assert pulled.status_code == 200
    pending2 = await client.get(
        "/internal/alerts/pending-acks",
        headers=_sign(secret, "GET", "/internal/alerts/pending-acks", b""),
    )
    assert not any(i["alert_id"] == alert_id for i in pending2.json()["items"])
