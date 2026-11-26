import pytest

from tests.helpers_shop import buy_visits, staff_token


@pytest.mark.asyncio
async def test_campaign_code_claim(client):
    token = (await client.post("/api/auth/wechat", json={"code": "v"})).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    # 示例活动券码 DEMOCODE1
    r = await client.post("/api/marketing/campaigns/claim", headers=h, json={"code": "DEMOCODE1"})
    assert r.status_code == 200, r.text
    assert r.json().get("ok") is True


@pytest.mark.asyncio
async def test_voucher_gone(client):
    token = (await client.post("/api/auth/wechat", json={"code": "vg"})).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/marketing/vouchers/redeem", headers=h, json={"code": "X"})
    assert r.status_code == 410


@pytest.mark.asyncio
async def test_shop_and_features(client):
    token = (await client.post("/api/auth/wechat", json={"code": "shop1"})).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    feats = await client.get("/api/site/features")
    assert feats.status_code == 200
    assert "wifi" in feats.json()
    await buy_visits(client, h, visits=2, key="shop-smoke")
    me = await client.get("/api/shop/me", headers=h)
    assert me.status_code == 200
    assert me.json()["session_remaining"] >= 2
    staff = {"Authorization": f"Bearer {await staff_token(client)}"}
    await client.patch(
        "/api/admin/settings",
        headers=staff,
        json={"rank_enabled": False, "points_enabled": False, "printer_enabled": False},
    )
    feats2 = await client.get("/api/site/features")
    assert feats2.json()["rank_enabled"] is False
    rank = await client.get("/api/rank")
    assert rank.json()["enabled"] is False


@pytest.mark.asyncio
async def test_production_simulate_guard():
    from app.config import Settings

    with pytest.raises(SystemExit):
        Settings(app_env="production", simulate_payment=True).validate_boot()
