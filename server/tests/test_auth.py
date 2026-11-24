import pytest


@pytest.mark.asyncio
async def test_login_and_me(client):
    r = await client.post("/api/auth/wechat", json={"code": "dev"})
    assert r.status_code == 200
    tokens = r.json()
    me = await client.get("/api/me".replace("/api/me", "/api/auth/me"), headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    assert me.json()["id"]
