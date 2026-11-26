"""进程内短 TTL 缓存；单进程部署，写后按前缀失效。"""

from __future__ import annotations

import time
from threading import Lock
from typing import Any


class TtlCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            row = self._data.get(key)
            if row is None:
                return None
            expires, value = row
            if expires < time.time():
                self._data.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl_sec: float) -> None:
        with self._lock:
            self._data[key] = (time.time() + max(0.1, ttl_sec), value)

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)

    def invalidate_prefix(self, prefix: str) -> None:
        with self._lock:
            dead = [k for k in self._data if k.startswith(prefix)]
            for k in dead:
                del self._data[k]

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


cache = TtlCache()
