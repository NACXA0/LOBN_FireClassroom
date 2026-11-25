from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.schemas import ShopOrderBody
from app.security.jwt_auth import current_user
from app.services import shop as shop_svc

router = APIRouter(prefix="/api/shop", tags=["商品"])


@router.get("/products")
async def products(session: AsyncSession = Depends(get_session)):
    from app.services import stores as stores_svc

    stores = await stores_svc.list_stores(session, enabled_only=True)
    store_count = len(stores)
    store_name = {s.id: s.name for s in stores}
    items = await shop_svc.list_products(session, enabled_only=True)
    out = []
    for p in items:
        d = shop_svc.product_public(p, store_count=store_count)
        if p.kind == "course_pack":
            d["course_titles"] = await shop_svc.course_titles_for_product(session, p)
        ids = d.get("store_ids") or []
        d["store_names"] = [store_name[i] for i in ids if i in store_name] if ids else []
        out.append(d)
    return {"items": out, "store_count": store_count}


@router.post("/orders")
async def create_order(
    body: ShopOrderBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    return await shop_svc.place_order(
        session,
        user_id=user.id or 0,
        product_id=body.product_id,
        idempotency_key=body.idempotency_key,
    )


@router.get("/me")
async def my_entitlements(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    summary = await shop_svc.user_entitlement_summary(session, user.id or 0)
    await session.commit()
    return summary
