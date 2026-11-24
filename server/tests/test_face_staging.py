import io

import pytest


@pytest.mark.asyncio
async def test_face_enroll_message(client):
    token = (await client.post("/api/auth/wechat", json={"code": "face"})).json()["access_token"]
    files = {"file": ("a.jpg", io.BytesIO(b"\xff\xd8\xff\xd9"), "image/jpeg")}
    # 最小 jpeg 可能无法通过后续质量门控，但云端只暂存
    r = await client.post("/api/face/enroll", headers={"Authorization": f"Bearer {token}"}, files=files)
    assert r.status_code == 200
    assert "不长期保存" in r.json()["message"]
