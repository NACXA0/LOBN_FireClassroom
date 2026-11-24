import pytest


@pytest.mark.asyncio
async def test_voucher_redeem(client):
    token = (await client.post("/api/auth/wechat", json={"code": "v"})).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/marketing/vouchers/redeem", headers=h, json={"code": "SELF100"})
    assert r.status_code == 200
    assert "门禁地址" not in r.json().get("message", "") or "不含门禁" in r.json()["message"]


@pytest.mark.asyncio
async def test_production_simulate_guard():
    from app.config import Settings
    import pytest

    with pytest.raises(SystemExit):
        Settings(app_env="production", simulate_payment=True).validate_boot()
