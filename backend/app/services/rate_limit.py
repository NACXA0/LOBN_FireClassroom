"""滑动窗口限流。登录按账号键；业务写/读按员工身份。"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request


class SlidingWindow:
    def __init__(self, *, max_keys: int = 20_000) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self._max_keys = max_keys

    def check(self, key: str, *, limit: int, window_sec: float) -> None:
        now = time.time()
        cutoff = now - window_sec
        with self._lock:
            if len(self._hits) > self._max_keys:
                # 防止键无限增长：丢弃最旧一半空队列键
                stale = [k for k, q in self._hits.items() if not q or q[-1] < cutoff]
                for k in stale[: max(1, len(stale) // 2) or 1000]:
                    self._hits.pop(k, None)
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(429, "请求过于频繁，请稍后再试")
            q.append(now)


limiter = SlidingWindow()


def _client_hint(request: Request | None) -> str:
    if request is None:
        return "anon"
    # 仅作辅键；主限流靠账号。X-Forwarded-For 取首段作弱提示。
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    host = forwarded or (request.client.host if request.client else "") or "anon"
    return host[:64]


def limit_login(request: Request | None = None, *, username: str = "") -> None:
    """登录限流：按用户名 + 弱客户端提示，防撞库。开发环境也启用（较松）。"""
    from app.config import settings

    key_user = (username or "").strip().lower() or "empty"
    hint = _client_hint(request)
    if settings.is_prod:
        limiter.check(f"login:u:{key_user}", limit=8, window_sec=60)
        limiter.check(f"login:h:{hint}", limit=20, window_sec=60)
    else:
        limiter.check(f"login:u:{key_user}", limit=60, window_sec=60)


def limit_ticket_poll(ticket_id: str) -> None:
    from app.config import settings

    if not settings.is_prod:
        return
    limiter.check(f"ticket:{ticket_id}", limit=1, window_sec=1)


def limit_staff_write(actor: str) -> None:
    from app.config import settings

    if not settings.is_prod:
        return
    limiter.check(f"write:{actor or 'anon'}", limit=30, window_sec=60)


def limit_staff_read(actor: str, *, bucket: str = "list") -> None:
    """列表/大屏等读接口防刷。"""
    from app.config import settings

    if not settings.is_prod:
        return
    limits = {
        "list": (60, 60),
        "dashboard": (20, 60),
        "heavy": (12, 60),
    }
    lim, win = limits.get(bucket, (60, 60))
    limiter.check(f"read:{bucket}:{actor or 'anon'}", limit=lim, window_sec=win)
