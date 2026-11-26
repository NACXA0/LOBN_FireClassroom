from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import ProductOrder, RefundRequest, User
from app.schemas import InvoiceCreateBody, RefundApplyBody, ShopOrderBody
from app.security.jwt_auth import current_user
from app.services import refunds as refund_svc
from app.services import shop as shop_svc
from app.models import InvoiceRequest
import time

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
        openid=user.openid or "",
    )


@router.post("/orders/{order_id}/pay")
async def pay_order(
    order_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    order = await session.get(ProductOrder, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(404, "订单不存在")
    pay = await shop_svc.start_payment(session, order, openid=user.openid or "")
    await session.commit()
    return {"ok": True, "pay": pay, **(await shop_svc.order_public(session, order))}


@router.get("/orders")
async def my_orders(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    rows = list(
        (
            await session.exec(
                select(ProductOrder)
                .where(ProductOrder.user_id == user.id)
                .order_by(col(ProductOrder.id).desc())
                .limit(100)
            )
        ).all()
    )
    return {"items": [await shop_svc.order_public(session, o) for o in rows]}


@router.get("/orders/{order_id}")
async def my_order(
    order_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    order = await session.get(ProductOrder, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(404, "订单不存在")
    return await shop_svc.order_public(session, order)


@router.post("/orders/{order_id}/refund")
async def apply_refund(
    order_id: int,
    body: RefundApplyBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    return await refund_svc.request_refund(
        session, order_id=order_id, user_id=user.id or 0, reason=body.reason
    )


@router.get("/orders/{order_id}/refund-preview")
async def refund_preview(
    order_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    order = await session.get(ProductOrder, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(404, "订单不存在")
    fen, note = await refund_svc.compute_auto_refund_fen(session, order)
    return {"amount_fen": fen, "note": note, "manual": fen is None}


@router.post("/orders/{order_id}/invoice")
async def apply_invoice(
    order_id: int,
    body: InvoiceCreateBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    order = await session.get(ProductOrder, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(404, "订单不存在")
    if order.pay_status not in ("paid", "partial_refunded") and order.status != "paid":
        raise HTTPException(400, "未支付订单不可开票")
    row = InvoiceRequest(
        order_id=str(order_id),
        ref_type="product_order",
        ref_id=str(order_id),
        user_id=user.id or 0,
        title=body.title,
        tax_no=body.tax_no,
        email=body.email,
        status="requested",
        created_at=time.time(),
        updated_at=time.time(),
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return {"id": row.id, "status": row.status}


@router.get("/me")
async def my_entitlements(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    summary = await shop_svc.user_entitlement_summary(session, user.id or 0)
    await session.commit()
    return summary
