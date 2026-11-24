from __future__ import annotations

import httpx
from loguru import logger

from app.config import settings


async def code2session(code: str) -> dict:
    """开发模式：code=dev 返回固定 openid。"""
    if settings.simulate_payment or not settings.wechat_appid:
        return {"openid": f"dev_{code or 'anon'}", "session_key": "dev"}
    url = "https://api.weixin.qq.com/sns/jscode2session"
    params = {
        "appid": settings.wechat_appid,
        "secret": settings.wechat_secret,
        "js_code": code,
        "grant_type": "authorization_code",
    }
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url, params=params)
    data = resp.json()
    if "openid" not in data:
        logger.warning("微信登录失败: {}", data)
        raise RuntimeError(data.get("errmsg", "微信登录失败"))
    return data
