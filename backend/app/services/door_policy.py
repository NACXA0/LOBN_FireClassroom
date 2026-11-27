"""每扇门的点按 / 识别原子组合。不提供场景预设。"""

from __future__ import annotations

import time
from typing import Any

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import DoorSighting, SiteSettings, Store

SIGHTING_TTL_SEC = 15
VALID_OPS = ("or", "and")


def _norm_op(raw: str | None) -> str:
    op = (raw or "or").strip().lower()
    return op if op in VALID_OPS else "or"


def door_cfg(store: Store, target: str) -> dict[str, Any]:
    """单扇门配置。target=gate|inner。"""
    tgt = target if target in ("gate", "inner") else "gate"
    if tgt == "gate":
        exists = bool(store.has_gate)
        tap = bool(getattr(store, "gate_tap", True))
        sense = bool(getattr(store, "gate_sense", False))
        op = _norm_op(getattr(store, "gate_op", "or"))
    else:
        exists = bool(store.has_inner)
        tap = bool(getattr(store, "inner_tap", False))
        sense = bool(getattr(store, "inner_sense", True))
        op = _norm_op(getattr(store, "inner_op", "or"))
    if not exists:
        tap = False
        sense = False
    return {
        "target": tgt,
        "exists": exists,
        "tap": tap,
        "sense": sense,
        "op": op if (tap and sense) else "or",
        "show_button": bool(exists and tap),
        "sense_only": bool(exists and sense and not tap),
        "and_mode": bool(exists and tap and sense and op == "and"),
        "or_mode": bool(exists and tap and sense and op == "or"),
        "face_pulses": bool(exists and sense and (not tap or op == "or")),
        "face_records_only": bool(exists and sense and tap and op == "and"),
        "learner_blocked": bool(exists and not tap and not sense),
    }


def store_door_policy(store: Store) -> dict[str, Any]:
    return {
        "gate": door_cfg(store, "gate"),
        "inner": door_cfg(store, "inner"),
        "tap_targets": [
            t
            for t in ("gate", "inner")
            if door_cfg(store, t)["show_button"]
        ],
        "any_sense": bool(
            door_cfg(store, "gate")["sense"] or door_cfg(store, "inner")["sense"]
        ),
    }


def apply_defaults_from_site(store: Store, cfg: SiteSettings | None) -> None:
    """用旧全站三开关填店级默认（仅当字段尚为模型默认且需迁移时调用）。"""
    button = True if cfg is None else bool(cfg.button_open_enabled)
    face = True if cfg is None else bool(cfg.face_auto_open)
    store.gate_tap = bool(button)
    store.gate_sense = False
    store.gate_op = "or"
    store.inner_tap = False
    store.inner_sense = bool(face)
    store.inner_op = "or"


def migrate_store_from_site(store: Store, cfg: SiteSettings) -> bool:
    """
    一次性：若店仍是「大门点按 + 里门识别」以外的旧默认，且全站开关与之不同，则按全站迁移。
    返回是否改写了字段。
    """
    # 已显式配置过（非初始组合）则不覆盖：用 features 标记不现实；
    # 约定：迁移只在「当前值等于创建默认」时用全站开关覆盖。
    is_factory = (
        bool(getattr(store, "gate_tap", True)) is True
        and bool(getattr(store, "gate_sense", False)) is False
        and bool(getattr(store, "inner_tap", False)) is False
        and bool(getattr(store, "inner_sense", True)) is True
    )
    if not is_factory:
        return False
    button = bool(cfg.button_open_enabled)
    face = bool(cfg.face_auto_open)
    # 工厂默认就是 button=True, face=True；若全站也如此则无需写
    if button and face:
        return False
    store.gate_tap = button
    store.gate_sense = False
    store.gate_op = "or"
    store.inner_tap = False
    store.inner_sense = face
    store.inner_op = "or"
    return True


def parse_door_patch(data: dict) -> dict[str, Any]:
    """从 Store PATCH 中提取并规范化门策略字段。"""
    out: dict[str, Any] = {}
    for key in ("has_gate", "has_inner", "gate_tap", "gate_sense", "inner_tap", "inner_sense"):
        if key in data and data[key] is not None:
            out[key] = bool(data[key])
    for key in ("gate_op", "inner_op"):
        if key in data and data[key] is not None:
            out[key] = _norm_op(str(data[key]))
    return out


async def record_sighting(
    session: AsyncSession,
    *,
    store_id: int,
    target: str,
    user_id: int,
) -> DoorSighting:
    tgt = target if target in ("gate", "inner") else "gate"
    now = time.time()
    # 同用户同门短时内复用一行，避免刷表
    row = (
        await session.exec(
            select(DoorSighting)
            .where(
                DoorSighting.store_id == int(store_id),
                DoorSighting.target == tgt,
                DoorSighting.user_id == int(user_id),
                DoorSighting.seen_at >= now - SIGHTING_TTL_SEC,
            )
            .order_by(col(DoorSighting.seen_at).desc())
        )
    ).first()
    if row:
        row.seen_at = now
    else:
        row = DoorSighting(
            store_id=int(store_id),
            target=tgt,
            user_id=int(user_id),
            seen_at=now,
        )
        session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def recent_sighting(
    session: AsyncSession,
    *,
    store_id: int,
    target: str,
    user_id: int,
    ttl_sec: int = SIGHTING_TTL_SEC,
) -> DoorSighting | None:
    tgt = target if target in ("gate", "inner") else "gate"
    now = time.time()
    return (
        await session.exec(
            select(DoorSighting)
            .where(
                DoorSighting.store_id == int(store_id),
                DoorSighting.target == tgt,
                DoorSighting.user_id == int(user_id),
                DoorSighting.seen_at >= now - max(1, int(ttl_sec)),
            )
            .order_by(col(DoorSighting.seen_at).desc())
        )
    ).first()


async def purge_old_sightings(session: AsyncSession, *, older_than_sec: int = 3600) -> int:
    cutoff = time.time() - older_than_sec
    rows = list(
        (
            await session.exec(select(DoorSighting).where(DoorSighting.seen_at < cutoff).limit(500))
        ).all()
    )
    for row in rows:
        await session.delete(row)
    if rows:
        await session.commit()
    return len(rows)
