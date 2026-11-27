from __future__ import annotations

import json
import time

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import Room, SiteSettings, Store
from app.services import door_policy as door_pol
from app.services import site_settings as settings_svc
from app.services.classroom import get_primary_room, room_public_dict


def parse_id_list(raw: str | list | None) -> list[int]:
    if isinstance(raw, list):
        out: list[int] = []
        for x in raw:
            try:
                out.append(int(x))
            except (TypeError, ValueError):
                continue
        return out
    try:
        data = json.loads(raw or "[]")
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    out = []
    for x in data:
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            continue
    return out


def dump_id_list(ids: list[int] | None) -> str:
    return json.dumps([int(x) for x in (ids or [])], ensure_ascii=False)


def product_allows_store(store_ids_raw: str | list | None, store_id: int) -> bool:
    ids = parse_id_list(store_ids_raw)
    if not ids:
        return True
    return int(store_id) in ids


def short_address(store: Store) -> str:
    short = (store.address_short or "").strip()
    if short:
        return short
    full = (store.address or "").strip()
    if not full:
        return (store.name or "门店").strip() or "门店"
    return full if len(full) <= 12 else full[:12] + "…"


def _door_fields(store: Store) -> dict:
    return {
        "has_gate": bool(store.has_gate),
        "has_inner": bool(store.has_inner),
        "gate_tap": bool(getattr(store, "gate_tap", True)),
        "gate_sense": bool(getattr(store, "gate_sense", False)),
        "gate_op": door_pol._norm_op(getattr(store, "gate_op", "or")),
        "inner_tap": bool(getattr(store, "inner_tap", False)),
        "inner_sense": bool(getattr(store, "inner_sense", True)),
        "inner_op": door_pol._norm_op(getattr(store, "inner_op", "or")),
        "door_policy": door_pol.store_door_policy(store),
    }


def store_public(store: Store, *, current_id: int | None = None) -> dict:
    lat = float(store.latitude or 0)
    lng = float(store.longitude or 0)
    return {
        "id": store.id,
        "name": store.name,
        "room_id": store.room_id,
        "address": (store.address or "").strip(),
        "address_short": short_address(store),
        "latitude": lat,
        "longitude": lng,
        "has_location": abs(lat) > 1e-6 or abs(lng) > 1e-6,
        **_door_fields(store),
        "service_qr_url": (store.service_qr_url or "").strip(),
        "enabled": bool(store.enabled),
        "sort_order": store.sort_order,
        "current": current_id is not None and store.id == current_id,
    }


def store_admin_dict(store: Store) -> dict:
    return {
        **store_public(store),
        "wifi_ssid": store.wifi_ssid or "",
        "wifi_password": store.wifi_password or "",
        "wifi_connect_enabled": bool(store.wifi_connect_enabled),
        "service_phones": store.service_phones or "[]",
        "guide_body": store.guide_body or "[]",
        "emergency_phone": store.emergency_phone or "",
        "printer_enabled": bool(store.printer_enabled),
        "has_hmac_secret": bool((store.hmac_secret or "").strip()),
    }


def features_for_store(store: Store, cfg: SiteSettings) -> dict:
    """店级公开能力 + 全局开关。"""
    phones = settings_svc.parse_service_phones(store.service_phones)
    ssid = (store.wifi_ssid or "").strip()
    return {
        "store_id": store.id,
        "display_name": store.name or "消防教室",
        "emergency_phone": store.emergency_phone or cfg.emergency_phone or "",
        "address": (store.address or "").strip(),
        "address_short": short_address(store),
        "latitude": float(store.latitude or 0),
        "longitude": float(store.longitude or 0),
        "service_qr_url": (store.service_qr_url or "").strip(),
        **_door_fields(store),
        "room_id": store.room_id,
        "wifi": {
            "ssid": ssid,
            "password": (store.wifi_password or "") if ssid else "",
            "connect_enabled": bool(store.wifi_connect_enabled and ssid),
            "show": bool(ssid),
        },
        "service": {
            "phones": phones,
            "show": bool(phones),
        },
        "printer_enabled": bool(store.printer_enabled),
        "rank_enabled": bool(cfg.rank_enabled),
        "points_enabled": bool(cfg.points_enabled),
        "points_per_hour": max(0, int(cfg.points_per_hour or 0)),
        "session_valid_hours": max(0, int(cfg.session_valid_hours or 0)),
        "guide": settings_svc.parse_guide_body(store.guide_body or cfg.guide_body),
        "features_version": int(cfg.features_version or 1),
        "updated_at": cfg.updated_at,
        # 固定媒体路径前缀：库内存 /uploads/... 或绝对 URL；客户端用此拼 ESA
        "media_public_base": (settings.media_public_base or "").rstrip("/"),
    }


async def list_stores(session: AsyncSession, *, enabled_only: bool = True) -> list[Store]:
    q = select(Store)
    if enabled_only:
        q = q.where(Store.enabled == True)  # noqa: E712
    q = q.order_by(Store.sort_order, Store.id)
    return list((await session.exec(q)).all())


async def get_store(
    session: AsyncSession, store_id: int | None, *, allow_disabled: bool = False
) -> Store:
    await ensure_default_store(session)
    if store_id:
        store = await session.get(Store, int(store_id))
        if store is None:
            raise HTTPException(404, "门店不存在")
        if not store.enabled and not allow_disabled:
            raise HTTPException(404, "门店不可用")
        return store
    rows = await list_stores(session, enabled_only=True)
    if not rows:
        raise HTTPException(404, "门店未配置")
    return rows[0]


async def get_store_room(session: AsyncSession, store_id: int | None) -> tuple[Store, Room]:
    store = await get_store(session, store_id)
    room = await session.get(Room, store.room_id)
    if room is None or not room.enabled:
        # 回退主教室
        room = await get_primary_room(session)
    return store, room


async def store_id_for_room(session: AsyncSession, room_id: int) -> int:
    row = (
        await session.exec(select(Store).where(Store.room_id == room_id).order_by(Store.id))
    ).first()
    if row and row.id:
        return int(row.id)
    return 1


async def ensure_default_store(session: AsyncSession) -> Store:
    existing = (await session.exec(select(Store).limit(1))).first()
    if existing:
        return existing
    room = await get_primary_room(session)
    cfg = await settings_svc.get_or_create(session)
    name = (cfg.display_name or room.name or "消防教室").strip() or "消防教室"
    short = (cfg.address_short or "").strip() or name
    store = Store(
        id=1,
        name=name,
        room_id=room.id or 1,
        address=cfg.address or "",
        address_short=short,
        latitude=float(cfg.latitude or 0),
        longitude=float(cfg.longitude or 0),
        service_qr_url=cfg.service_qr_url or "",
        has_gate=True,
        has_inner=True,
        wifi_ssid=cfg.wifi_ssid or "",
        wifi_password=cfg.wifi_password or "",
        wifi_connect_enabled=bool(cfg.wifi_connect_enabled),
        service_phones=cfg.service_phones or "[]",
        guide_body=cfg.guide_body or "[]",
        emergency_phone=cfg.emergency_phone or "",
        printer_enabled=bool(cfg.printer_enabled),
        enabled=True,
        sort_order=0,
    )
    door_pol.apply_defaults_from_site(store, cfg)
    session.add(store)
    await session.commit()
    await session.refresh(store)
    return store


async def create_store(session: AsyncSession, data: dict) -> Store:
    name = (data.get("name") or "").strip() or "新门店"
    # 新建 Room
    room = Room(name=name, enabled=True, gate_connected=False, gate_status="disconnected")
    session.add(room)
    await session.flush()
    store = Store(
        name=name,
        room_id=room.id or 1,
        address=data.get("address") or "",
        address_short=data.get("address_short") or "",
        latitude=float(data.get("latitude") or 0),
        longitude=float(data.get("longitude") or 0),
        service_qr_url=data.get("service_qr_url") or "",
        has_gate=bool(data.get("has_gate", True)),
        has_inner=bool(data.get("has_inner", True)),
        gate_tap=bool(data.get("gate_tap", True)),
        gate_sense=bool(data.get("gate_sense", False)),
        gate_op=door_pol._norm_op(data.get("gate_op")),
        inner_tap=bool(data.get("inner_tap", False)),
        inner_sense=bool(data.get("inner_sense", True)),
        inner_op=door_pol._norm_op(data.get("inner_op")),
        wifi_ssid=data.get("wifi_ssid") or "",
        wifi_password=data.get("wifi_password") or "",
        wifi_connect_enabled=bool(data.get("wifi_connect_enabled", False)),
        service_phones=data.get("service_phones") or "[]",
        guide_body=data.get("guide_body") or "[]",
        emergency_phone=data.get("emergency_phone") or "",
        printer_enabled=bool(data.get("printer_enabled", False)),
        enabled=bool(data.get("enabled", True)),
        sort_order=int(data.get("sort_order") or 0),
    )
    session.add(store)
    await session.commit()
    await session.refresh(store)
    return store


async def update_store(session: AsyncSession, store_id: int, data: dict) -> Store:
    store = await session.get(Store, store_id)
    if store is None:
        raise HTTPException(404, "门店不存在")
    door_patch = door_pol.parse_door_patch(data)
    for k, v in data.items():
        if k == "hmac_secret":
            # 允许显式清空；None 表示不改
            if v is not None:
                store.hmac_secret = str(v).strip()
            continue
        if k in door_patch:
            continue
        if v is not None and hasattr(store, k) and k not in ("id", "room_id", "created_at"):
            setattr(store, k, v)
    for k, v in door_patch.items():
        setattr(store, k, v)
    # 同步 Room 名
    if "name" in data and data["name"]:
        room = await session.get(Room, store.room_id)
        if room:
            room.name = str(data["name"])
    await session.commit()
    await session.refresh(store)
    return store


async def door_payload(
    session: AsyncSession,
    store_id: int | None,
    *,
    user_id: int | None = None,
) -> dict:
    store, room = await get_store_room(session, store_id)
    d = room_public_dict(room)
    d["store_id"] = store.id
    d.update(_door_fields(store))
    policy = d["door_policy"]
    seen = {"gate": False, "inner": False, "gate_at": None, "inner_at": None}
    if user_id:
        for tgt in ("gate", "inner"):
            cfg = policy[tgt]
            if not cfg.get("and_mode"):
                continue
            hit = await door_pol.recent_sighting(
                session, store_id=store.id or 1, target=tgt, user_id=int(user_id)
            )
            if hit:
                seen[tgt] = True
                seen[f"{tgt}_at"] = hit.seen_at
    d["seen"] = seen
    return d
