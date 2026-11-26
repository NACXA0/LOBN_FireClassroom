import pytest


@pytest.mark.asyncio
async def test_login_and_me(client):
    r = await client.post("/api/auth/wechat", json={"code": "dev"})
    assert r.status_code == 200
    tokens = r.json()
    me = await client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["id"]


@pytest.mark.asyncio
async def test_profile_update_no_phone(client):
    r = await client.post("/api/auth/wechat", json={"code": "profile_user"})
    token = r.json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    patched = await client.patch(
        "/api/auth/profile",
        headers=h,
        json={"nickname": "小明"},
    )
    assert patched.status_code == 200
    assert patched.json()["nickname"] == "小明"
    assert "avatar_url" not in patched.json()
    me = await client.get("/api/auth/me", headers=h)
    assert me.json()["nickname"] == "小明"
    assert "phone" not in me.json()
    assert "avatar_url" not in me.json()

