from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient


@pytest_asyncio.fixture
async def client(tmp_path, monkeypatch):
    import app.config as cfg
    import app.db as dbmod

    # 就地改 settings，避免其它模块仍引用旧对象
    cfg.settings.app_env = "development"
    # 与本地 config 一致：非生产可开模拟支付；需强鉴权的用例再临时改 is_prod
    cfg.settings.is_prod = False
    cfg.settings.simulate_payment = True
    cfg.settings.data_dir = str(tmp_path)
    cfg.settings.hmac_cloud_secret = "test-hmac-secret-key-32bytes-ok!"
    cfg.settings.jwt_secret = "test-jwt-secret-key-32-bytes-long!"
    cfg.settings.jwt_refresh_secret = "test-refresh-secret-key-32bytes!"
    cfg.settings.admin_console_enabled = True
    cfg.settings.staff_access_windows = {
        "admin": {"weekdays": [1, 2, 3, 4, 5, 6, 7], "hour_start": 0, "hour_end": 23},
        "manager": {"weekdays": [1, 2, 3, 4, 5, 6, 7], "hour_start": 0, "hour_end": 23},
        "ops": {"weekdays": [1, 2, 3, 4, 5, 6, 7], "hour_start": 0, "hour_end": 23},
    }
    dbmod._engine = None
    dbmod._session_factory = None

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        async with app.router.lifespan_context(app):
            yield ac
