"""管理端开关与开启时段门禁。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.config import settings

# START.sh / 运维可写此文件覆盖配置：内容 "1"/"0"/"true"/"false"
CONSOLE_FLAG = "admin_console.enabled"

ROLE_KEYS = ("admin", "manager", "ops", "teacher")


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(settings.timezone or "Asia/Shanghai")
    except Exception:
        return ZoneInfo("Asia/Shanghai")


def console_flag_path() -> Path:
    return settings.data_path() / CONSOLE_FLAG


def read_console_enabled() -> bool:
    """运行时开关优先于配置文件；文件不存在则用 config.admin_console_enabled。"""
    path = console_flag_path()
    if path.exists():
        raw = path.read_text(encoding="utf-8").strip().lower()
        if raw in ("0", "false", "off", "no", "disabled"):
            return False
        if raw in ("1", "true", "on", "yes", "enabled"):
            return True
    return bool(getattr(settings, "admin_console_enabled", True))


def set_console_enabled(enabled: bool) -> None:
    console_flag_path().write_text("1\n" if enabled else "0\n", encoding="utf-8")


def _window_for(role: str) -> dict:
    windows = getattr(settings, "staff_access_windows", None) or {}
    if isinstance(windows, dict) and role in windows and isinstance(windows[role], dict):
        return windows[role]
    # 默认：周一～周日，4～22 点（含）
    return {"weekdays": [1, 2, 3, 4, 5, 6, 7], "hour_start": 4, "hour_end": 22}


def is_within_window(role: str, when: datetime | None = None) -> bool:
    role = role if role in ROLE_KEYS else "ops"
    win = _window_for(role)
    now = when or datetime.now(_tz())
    if now.tzinfo is None:
        now = now.replace(tzinfo=_tz())
    else:
        now = now.astimezone(_tz())
    # Python weekday: Mon=0 … Sun=6 → 配置用 1～7
    wd = now.weekday() + 1
    weekdays = win.get("weekdays") or [1, 2, 3, 4, 5, 6, 7]
    weekdays = [int(x) for x in weekdays]
    if wd not in weekdays:
        return False
    hour_start = int(win.get("hour_start", 4))
    hour_end = int(win.get("hour_end", 22))
    h = now.hour
    if hour_start <= hour_end:
        return hour_start <= h <= hour_end
    # 跨午夜：如 22～4
    return h >= hour_start or h <= hour_end


def role_key_for_principal(principal) -> str:
    if getattr(principal, "is_admin", False) or getattr(principal, "legacy", False):
        return "admin"
    roles = getattr(principal, "store_roles", {}) or {}
    sid = getattr(principal, "active_store_id", None)
    if sid is not None and roles.get(int(sid)) == "manager":
        return "manager"
    if any(r == "manager" for r in roles.values()):
        return "manager"
    if getattr(principal, "in_teacher_console", False) or (
        getattr(principal, "is_teacher", False) and not roles
    ):
        return "teacher"
    return "ops"


def assert_console_open() -> None:
    if not read_console_enabled():
        raise HTTPException(503, "管理端已关闭，请联系运维在 START.sh 中开启")


def assert_access_window(role: str) -> None:
    if not is_within_window(role):
        win = _window_for(role)
        raise HTTPException(
            403,
            f"当前不在{role}开启时段（周{win.get('weekdays')} {win.get('hour_start')}–{win.get('hour_end')}时）",
        )


def assert_staff_access(principal=None, *, role: str | None = None) -> None:
    """登录后与受保护接口共用：开关 + 时段。"""
    assert_console_open()
    r = role or (role_key_for_principal(principal) if principal is not None else "admin")
    assert_access_window(r)


def access_status_public() -> dict:
    now = datetime.now(_tz())
    return {
        "admin_console_enabled": read_console_enabled(),
        "timezone": settings.timezone,
        "now": now.isoformat(),
        "windows": {k: _window_for(k) for k in ROLE_KEYS},
        "within": {k: is_within_window(k, now) for k in ROLE_KEYS},
    }
