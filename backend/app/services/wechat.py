from __future__ import annotations

import httpx
from loguru import logger

from app.config import settings


_access_token: str = ""
_access_token_expires: float = 0.0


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


async def get_phone_number(phone_code: str) -> str:
    """用 getPhoneNumber 返回的 code 换手机号。开发模式：phone_code 直接当号码或 phone_13800138000。"""
    code = (phone_code or "").strip()
    if not code:
        raise RuntimeError("缺少手机号凭证")
    if settings.simulate_payment or not settings.wechat_appid:
        if code.startswith("phone_"):
            return code[6:]
        if code.isdigit():
            return code
        return "13800138000"
    token = await _client_credential_token()
    if not token:
        raise RuntimeError("无法获取微信 access_token")
    url = f"https://api.weixin.qq.com/wxa/business/getuserphonenumber?access_token={token}"
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(url, json={"code": code})
    data = resp.json()
    if data.get("errcode", 0) != 0:
        logger.warning("获取手机号失败: {}", data)
        raise RuntimeError(data.get("errmsg", "获取手机号失败"))
    info = data.get("phone_info") or {}
    phone = (info.get("purePhoneNumber") or info.get("phoneNumber") or "").strip()
    if not phone:
        raise RuntimeError("微信未返回手机号")
    return phone


async def _client_credential_token() -> str:
    import time

    global _access_token, _access_token_expires
    now = time.time()
    if _access_token and now < _access_token_expires - 60:
        return _access_token
    if not settings.wechat_appid or not settings.wechat_secret:
        return ""
    url = "https://api.weixin.qq.com/cgi-bin/token"
    params = {
        "grant_type": "client_credential",
        "appid": settings.wechat_appid,
        "secret": settings.wechat_secret,
    }
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url, params=params)
    data = resp.json()
    token = data.get("access_token") or ""
    if not token:
        logger.warning("获取 access_token 失败: {}", data)
        return ""
    _access_token = token
    _access_token_expires = now + float(data.get("expires_in") or 7200)
    return token


async def send_subscribe_message(
    *,
    openid: str,
    template_id: str,
    data: dict,
    page: str = "",
) -> bool:
    """发送订阅消息。开发无凭证时返回 False（调用方记 skipped）。"""
    token = await _client_credential_token()
    if not token:
        return False
    # 微信要求 data 为 { key: { value: "..." } }；此处做宽松包装
    wrapped = {}
    for k, v in (data or {}).items():
        if isinstance(v, dict) and "value" in v:
            wrapped[k] = v
        else:
            wrapped[k] = {"value": str(v)[:20]}
    body = {
        "touser": openid,
        "template_id": template_id,
        "data": wrapped,
    }
    if page:
        body["page"] = page
    url = f"https://api.weixin.qq.com/cgi-bin/message/subscribe/send?access_token={token}"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(url, json=body)
        result = resp.json()
        if result.get("errcode", 0) != 0:
            logger.warning("订阅消息失败: {}", result)
            return False
        return True
    except Exception:
        logger.exception("订阅消息请求异常")
        return False
