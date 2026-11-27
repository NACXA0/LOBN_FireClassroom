"""测试辅助：购买次卡权益后再预约。"""


def store_path(path: str, store_id: int = 1) -> str:
    """管理端门店端接口须带 as_store_id（管理员默认在平台端）。"""
    sep = "&" if "?" in path else "?"
    return f"{path}{sep}as_store_id={store_id}"


async def staff_token(client) -> str:
    r = await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


async def staff_headers(client, *, store_id: int | None = 1) -> dict:
    h = {"Authorization": f"Bearer {await staff_token(client)}"}
    return h


async def buy_visits(client, student_headers: dict, *, visits: int = 20, key: str = "visits") -> dict:
    staff_h = await staff_headers(client)
    created = await client.post(
        store_path("/api/admin/products"),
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
