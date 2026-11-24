from __future__ import annotations

import hashlib
import hmac
import time
from collections import OrderedDict

from fastapi import HTTPException, Request

from app.config import settings


class NonceCache:
    """有界 nonce 缓存，防止长期运行内存涨满。"""

    def __init__(self, max_size: int = 10000) -> None:
        self._items: OrderedDict[str, float] = OrderedDict()
        self._max = max_size

    def seen(self, nonce: str) -> bool:
        now = time.time()
        while self._items and now - next(iter(self._items.values())) > 600:
            self._items.popitem(last=False)
        while len(self._items) >= self._max:
            self._items.popitem(last=False)
        if nonce in self._items:
            return True
        self._items[nonce] = now
        return False


_nonces = NonceCache()


def verify_headers(method: str, path: str, body: bytes, headers: dict) -> None:
    global _nonces
    if _nonces._max != settings.nonce_cache_max:
        _nonces = NonceCache(settings.nonce_cache_max)
    ts = headers.get("x-lobn-timestamp") or headers.get("X-Lobn-Timestamp") or ""
    nonce = headers.get("x-lobn-nonce") or headers.get("X-Lobn-Nonce") or ""
    signature = headers.get("x-lobn-signature") or headers.get("X-Lobn-Signature") or ""
    try:
        tsf = float(ts)
    except ValueError as exc:
        raise HTTPException(401, "时间戳无效") from exc
    if abs(time.time() - tsf) > 60:
        raise HTTPException(401, "时间窗超时")
    if _nonces.seen(nonce):
        raise HTTPException(401, "nonce 重放")
    digest = hashlib.sha256(body).hexdigest()
    payload = f"{ts}\n{nonce}\n{method.upper()}\n{path}\n{digest}"
    expected = hmac.new(settings.hmac_cloud_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(401, "签名错误")


async def require_cloud_hmac(request: Request) -> bytes:
    body = await request.body()
    verify_headers(request.method, request.url.path, body, dict(request.headers))
    return body
