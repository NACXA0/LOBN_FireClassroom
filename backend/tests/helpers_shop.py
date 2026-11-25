"""测试辅助：购买次卡权益后再预约。"""


async def staff_token(client) -> str:
    r = await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    return r.json()["access_token"]


async def buy_visits(client, student_headers: dict, *, visits: int = 20, key: str = "visits") -> dict:
    staff_h = {"Authorization": f"Bearer {await staff_token(client)}"}
    created = await client.post(
        "/api/admin/products",
        headers=staff_h,
        json={
            "kind": "session_pack",
            "title": f"测试次卡{visits}",
            "price_fen": 100,
            "visit_count": visits,
            "enabled": True,
            "sort_order": 99,
        },
    )
    assert created.status_code == 200, created.text
    product_id = created.json()["id"]
    idem = key if len(key) >= 8 else (key + "-pad0000")[:16]
    order = await client.post(
        "/api/shop/orders",
        headers=student_headers,
        json={"product_id": product_id, "idempotency_key": idem},
    )
    assert order.status_code == 200, order.text
    assert order.json()["status"] == "paid"
    return order.json()
