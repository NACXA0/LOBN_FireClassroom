import pytest


@pytest.mark.asyncio
async def test_auth_mode_public(client):
    r = await client.get("/api/admin/auth-mode")
    assert r.status_code == 200
    assert r.json()["is_prod"] is False


@pytest.mark.asyncio
async def test_staff_requires_login(client):
    mode = await client.get("/api/admin/auth-mode")
    body = mode.json()
    assert body["is_prod"] is False
    assert body.get("wx_login") is True
    assert "demo_personas" not in body
    assert "demo_login" not in body

    # 无令牌一律拒绝（与生产一致）
    me = await client.get("/api/admin/me")
    assert me.status_code == 401

    rooms = await client.get("/api/admin/rooms")
    assert rooms.status_code == 401

    # 配置账号错误口令拒绝
    bad = await client.post("/api/admin/login", json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401

    ok = await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    assert ok.status_code == 200
    assert ok.json()["access_token"]


@pytest.mark.asyncio
async def test_staff_login_and_rooms(client):
    import app.config as cfg

    cfg.settings.is_prod = True
    # 生产禁止口令登录
    rejected = await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    assert rejected.status_code == 400

    cfg.settings.is_prod = False
    ok = await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    assert ok.status_code == 200
    token = ok.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = await client.get("/api/admin/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "staff"
    assert me.json()["legacy"] is False
    assert me.json()["phone"] == "13000000001"

    rooms = await client.get("/api/admin/rooms", headers=headers, params={"as_store_id": 1})
    assert rooms.status_code == 200
    assert len(rooms.json()["items"]) >= 1
    room = rooms.json()["items"][0]
    assert room["gate"]["status"] == "disconnected"
    assert room["inner"]["label"] == "里门"

    classroom = await client.get("/api/classroom")
    assert classroom.status_code == 200
    assert classroom.json()["gate"]["connected"] is False

    public = await client.get("/api/rooms")
    assert public.status_code == 200
    assert all(r["enabled"] for r in public.json())


@pytest.mark.asyncio
async def test_student_token_forbidden_on_admin(client):
    import app.config as cfg

    cfg.settings.is_prod = True
    r = await client.post("/api/auth/wechat", json={"code": "dev"})
    student = r.json()["access_token"]
    denied = await client.get(
        "/api/admin/me",
        headers={"Authorization": f"Bearer {student}"},
    )
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_staff_token_rejected_on_internal(client):
    ok = await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    staff = ok.json()["access_token"]
    # 无 HMAC → 401/403，店员 JWT 不能冒充总控
    r = await client.get(
        "/internal/grants/pending",
        headers={"Authorization": f"Bearer {staff}"},
    )
    assert r.status_code in (401, 403)


@pytest.mark.asyncio
async def test_grant_minutes_idempotent(client):
    from tests.helpers_shop import store_path

    await client.post("/api/auth/wechat", json={"code": "u1"})
    staff = (
        await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {staff}"}
    users = (await client.get(store_path("/api/admin/users"), headers=headers)).json()["items"]
    uid = users[0]["id"]

    body = {"user_id": uid, "minutes": 60, "idempotency_key": "grant-once-1", "note": "线下"}
    a = await client.post(store_path("/api/admin/ledger/grant"), headers=headers, json=body)
    b = await client.post(store_path("/api/admin/ledger/grant"), headers=headers, json=body)
    assert a.status_code == 200
    assert b.status_code == 200
    assert a.json()["balance_minutes"] == b.json()["balance_minutes"] == 60


@pytest.mark.asyncio
async def test_admin_cancel_booking(client):
    from tests.helpers_shop import buy_visits, store_path

    stu = (await client.post("/api/auth/wechat", json={"code": "booker"})).json()
    staff_tok = (
        await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    ).json()["access_token"]
    h = {"Authorization": f"Bearer {stu['access_token']}"}
    await client.patch(
        "/api/admin/settings",
        headers={"Authorization": f"Bearer {staff_tok}"},
        json={"min_notice_minutes": 0},
    )
    await buy_visits(client, h, visits=3, key="pre-book")
    import time

    start = time.time() + 3600
    end = start + 3600
    created = await client.post(
        "/api/bookings",
        headers=h,
        json={"room_id": 1, "start_ts": start, "end_ts": end},
    )
    assert created.status_code == 200
    bid = created.json()["id"]
    cancelled = await client.post(
        store_path(f"/api/admin/bookings/{bid}/cancel"),
        headers={"Authorization": f"Bearer {staff_tok}"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_admin_stats(client):
    from tests.helpers_shop import store_path

    staff = (
        await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    ).json()["access_token"]
    r = await client.get(store_path("/api/admin/stats"), headers={"Authorization": f"Bearer {staff}"})
    assert r.status_code == 200
    data = r.json()
    assert "bookings_7d" in data
    assert len(data["bookings_7d"]) == 7


@pytest.mark.asyncio
async def test_bookings_pagination_and_filter(client):
    from tests.helpers_shop import store_path

    staff = (
        await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {staff}"}
    r = await client.get(store_path("/api/admin/bookings?page=1&page_size=10&sort=id&order=desc"), headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert "total" in body and "page" in body and "items" in body


@pytest.mark.asyncio
async def test_patch_inner_door_status(client):
    from tests.helpers_shop import store_path

    staff = (
        await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {staff}"}
    rooms = (await client.get(store_path("/api/admin/rooms"), headers=headers)).json()["items"]
    rid = rooms[0]["id"]
    r = await client.patch(
        store_path(f"/api/admin/rooms/{rid}"),
        headers=headers,
        json={"inner_status": "closed"},
    )
    assert r.status_code == 200
    assert r.json()["inner"]["status"] == "closed"
    # 大门未连接时不可设 open
    bad = await client.patch(
        store_path(f"/api/admin/rooms/{rid}"),
        headers=headers,
        json={"gate_status": "open"},
    )
    assert bad.status_code == 400
