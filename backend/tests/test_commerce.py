import pytest

from tests.helpers_shop import buy_visits, staff_token, store_path


@pytest.mark.asyncio
async def test_order_snapshot_survives_product_edit(client):
    token = (await client.post("/api/auth/wechat", json={"code": "snap1"})).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    staff = {"Authorization": f"Bearer {await staff_token(client)}"}
    created = await client.post(
        store_path("/api/admin/products"),
        headers=staff,
        json={
            "kind": "session_pack",
            "title": "快照原名",
            "price_fen": 5000,
            "visit_count": 3,
            "enabled": True,
            "sort_order": 1,
        },
    )
    assert created.status_code == 200, created.text
    pid = created.json()["id"]
    order = await client.post(
        "/api/shop/orders",
        headers=h,
        json={"product_id": pid, "idempotency_key": "snap-order-001"},
    )
    assert order.status_code == 200, order.text
    body = order.json()
    assert body["status"] == "paid"
    assert body["snapshot"]["title"] == "快照原名"
    assert body["snapshot"]["visit_count"] == 3

    patched = await client.patch(
        store_path(f"/api/admin/products/{pid}"),
        headers=staff,
        json={"title": "改名后", "visit_count": 9, "price_fen": 99900},
    )
    assert patched.status_code == 200, patched.text
    detail = await client.get(f"/api/shop/orders/{body['id']}", headers=h)
    assert detail.status_code == 200
    assert detail.json()["product_title"] == "快照原名"
    assert detail.json()["snapshot"]["visit_count"] == 3


@pytest.mark.asyncio
async def test_refund_auto_ratio(client):
    token = (await client.post("/api/auth/wechat", json={"code": "rf1"})).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    staff = {"Authorization": f"Bearer {await staff_token(client)}"}
    await client.patch(
        "/api/admin/settings",
        headers=staff,
        json={"refund_auto_enabled": True, "refund_fee_percent": 0},
    )
    created = await client.post(
        store_path("/api/admin/products"),
        headers=staff,
        json={
            "kind": "session_pack",
            "title": "退款测",
            "price_fen": 10000,
            "visit_count": 2,
            "enabled": True,
            "sort_order": 1,
        },
    )
    pid = created.json()["id"]
    order = await client.post(
        "/api/shop/orders",
        headers=h,
        json={"product_id": pid, "idempotency_key": "refund-order-001"},
    )
    oid = order.json()["id"]
    # 未使用：应全额退
    r = await client.post(f"/api/shop/orders/{oid}/refund", headers=h, json={"reason": "不用了"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "refunded"
    assert r.json()["approved_fen"] == 10000


@pytest.mark.asyncio
async def test_invite_code_on_me(client):
    token = (await client.post("/api/auth/wechat", json={"code": "invme"})).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    me = await client.get("/api/auth/me", headers=h)
    assert me.status_code == 200
    assert me.json().get("invite_code")


@pytest.mark.asyncio
async def test_buy_visits_still_paid(client):
    token = (await client.post("/api/auth/wechat", json={"code": "buy1"})).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    await buy_visits(client, h, visits=2, key="buy-visits-ok")
