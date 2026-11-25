from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.services import site_settings as settings_svc
from app.services import stores as stores_svc

router = APIRouter(tags=["站点"])


@router.get("/api/site/features")
async def site_features(
    store_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    """公开能力：店级 Wi‑Fi/指引/地址 + 全局排行积分等。"""
    cfg = await settings_svc.get_or_create(session)
    store = await stores_svc.get_store(session, store_id)
    return stores_svc.features_for_store(store, cfg)


@router.get("/api/site/stores")
async def site_stores(
    current: int | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    """真实门店列表。"""
    await stores_svc.ensure_default_store(session)
    items = await stores_svc.list_stores(session, enabled_only=True)
    cur = current
    if cur is None and items:
        cur = items[0].id
    return {"items": [stores_svc.store_public(s, current_id=cur) for s in items]}
