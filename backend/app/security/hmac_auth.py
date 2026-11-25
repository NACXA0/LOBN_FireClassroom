from __future__ import annotations

import hashlib
import hmac
import time
from collections import OrderedDict

from fastapi import Depends, HTTPException, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import Store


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


def parse_store_id(request: Request) -> int:
    raw = (
        request.headers.get("x-lobn-store-id")
        or request.headers.get("X-Lobn-Store-Id")
        or request.query_params.get("store_id")
        or "1"
    )
    try:
        store_id = int(raw)
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, "store_id 无效") from exc
    if store_id < 1:
        raise HTTPException(400, "store_id 无效")
    return store_id


def verify_headers(method: str, path: str, body: bytes, headers: dict, *, secret: str) -> None:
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
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(401, "签名错误")


async def resolve_store_hmac_secret(session: AsyncSession, store_id: int) -> tuple[Store, str]:
    store = await session.get(Store, store_id)
    if store is None:
        raise HTTPException(404, "门店不存在")
    local = (store.hmac_secret or "").strip()
    secret = local if local else settings.hmac_cloud_secret
    if not secret:
        raise HTTPException(401, "门店 HMAC 未配置")
    return store, secret


async def require_cloud_hmac(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> bytes:
    """校验总控 HMAC，并把本店 store_id / room_id 写入 request.state。"""
    body = await request.body()
    store_id = parse_store_id(request)
    store, secret = await resolve_store_hmac_secret(session, store_id)
    verify_headers(request.method, request.url.path, body, dict(request.headers), secret=secret)
    request.state.lobn_store_id = int(store.id or store_id)
    request.state.lobn_room_id = int(store.room_id or 1)
    return body


def request_store_id(request: Request) -> int:
    return int(getattr(request.state, "lobn_store_id", 1) or 1)


def request_room_id(request: Request) -> int:
    return int(getattr(request.state, "lobn_room_id", 1) or 1)
