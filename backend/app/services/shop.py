from __future__ import annotations

import json
import time
from datetime import timedelta

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import Course, Entitlement, Product, ProductOrder
from app.services.site_settings import local_dt
from app.services.stores import dump_id_list, parse_id_list


def parse_course_ids(raw: str | list | None) -> list[int]:
    return parse_id_list(raw)


def dump_course_ids(ids: list[int] | None) -> str:
    return dump_id_list(ids)


def product_public(p: Product, *, store_count: int | None = None) -> dict:
    store_ids = parse_id_list(getattr(p, "store_ids", None))
    unavailable = 0
    if store_ids and store_count is not None and store_count > 0:
        unavailable = max(0, int(store_count) - len(set(store_ids)))
    return {
        "id": p.id,
        "kind": p.kind,
        "title": p.title,
        "price_fen": p.price_fen,
        "visit_count": p.visit_count,
        "valid_days": p.valid_days,
        "daily_visits": p.daily_visits,
        "course_ids": parse_course_ids(p.course_ids),
        "store_ids": store_ids,
        "stores_unavailable": unavailable,
        "enabled": p.enabled,
        "sort_order": p.sort_order,
    }


async def list_products(session: AsyncSession, *, enabled_only: bool = True) -> list[Product]:
    q = select(Product)
    if enabled_only:
        q = q.where(Product.enabled == True)  # noqa: E712
    q = q.order_by(Product.sort_order, Product.id)
    return list((await session.exec(q)).all())


async def create_product(session: AsyncSession, **kwargs) -> Product:
    kind = kwargs.get("kind")
    if kind not in ("session_pack", "subscription", "course_pack"):
        raise HTTPException(400, "商品类型须为 session_pack、subscription 或 course_pack")
    if kind == "session_pack" and int(kwargs.get("visit_count") or 0) < 1:
        raise HTTPException(400, "次卡次数至少为 1")
    if kind == "subscription" and int(kwargs.get("valid_days") or 0) < 1:
        raise HTTPException(400, "订阅天数至少为 1")
    if kind == "course_pack" and int(kwargs.get("valid_days") or 0) < 1:
        raise HTTPException(400, "课程套餐天数至少为 1")
    course_ids = kwargs.pop("course_ids", None)
    store_ids = kwargs.pop("store_ids", None)
    if kind != "course_pack":
        course_ids = []
    kwargs["course_ids"] = dump_course_ids(course_ids if isinstance(course_ids, list) else parse_course_ids(course_ids))
    kwargs["store_ids"] = dump_id_list(store_ids if isinstance(store_ids, list) else parse_id_list(store_ids))
    row = Product(**kwargs)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def update_product(session: AsyncSession, product_id: int, data: dict) -> Product:
    row = await session.get(Product, product_id)
    if row is None:
        raise HTTPException(404, "商品不存在")
    if "course_ids" in data:
        ids = data.pop("course_ids")
        data["course_ids"] = dump_course_ids(ids if isinstance(ids, list) else parse_course_ids(ids))
    if "store_ids" in data:
        ids = data.pop("store_ids")
        data["store_ids"] = dump_id_list(ids if isinstance(ids, list) else parse_id_list(ids))
    for k, v in data.items():
        if v is not None and hasattr(row, k):
            setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


async def _grant_entitlement(
    session: AsyncSession, *, user_id: int, product: Product, order: ProductOrder
) -> Entitlement:
    now = time.time()
    if product.kind == "subscription":
        expire = (local_dt(now) + timedelta(days=max(1, product.valid_days))).timestamp()
        ent = Entitlement(
            user_id=user_id,
            product_id=product.id or 0,
            order_id=order.id or 0,
            kind="subscription",
            remaining=0,
            expire_ts=expire,
            status="active",
        )
    elif product.kind == "course_pack":
        expire = (local_dt(now) + timedelta(days=max(1, product.valid_days))).timestamp()
        ent = Entitlement(
            user_id=user_id,
            product_id=product.id or 0,
            order_id=order.id or 0,
            kind="course_pack",
            remaining=0,
            expire_ts=expire,
            status="active",
        )
    else:
        ent = Entitlement(
            user_id=user_id,
            product_id=product.id or 0,
            order_id=order.id or 0,
            kind="session_pack",
            remaining=max(1, product.visit_count),
            expire_ts=0,
            status="active",
        )
    session.add(ent)
    await session.flush()
    return ent


async def place_order(
    session: AsyncSession,
    *,
    user_id: int,
    product_id: int,
    idempotency_key: str,
    source: str = "shop",
    voucher_id: int | None = None,
    amount_override: int | None = None,
) -> dict:
    existing = await session.exec(
        select(ProductOrder).where(ProductOrder.idempotency_key == idempotency_key)
    )
    old = existing.first()
    if old:
        return await order_public(session, old)

    product = await session.get(Product, product_id)
    if product is None or (not product.enabled and source == "shop"):
        raise HTTPException(404, "商品不可用")

    amount = amount_override if amount_override is not None else product.price_fen
    order = ProductOrder(
        user_id=user_id,
        product_id=product_id,
        amount_fen=amount,
        status="pending_pay",
        idempotency_key=idempotency_key,
        source=source,
        voucher_id=voucher_id,
    )
    session.add(order)
    await session.flush()

    can_pay = source in ("voucher", "admin") or settings.simulate_payment or amount == 0
    if not can_pay:
        await session.commit()
        await session.refresh(order)
        return {
            **(await order_public(session, order)),
            "simulated": False,
            "message": "待支付（微信支付未开通）",
        }

    order.status = "paid"
    order.paid_at = time.time()
    ent = await _grant_entitlement(session, user_id=user_id, product=product, order=order)
    await session.commit()
    await session.refresh(order)
    await session.refresh(ent)
    return {
        **(await order_public(session, order)),
        "entitlement_id": ent.id,
        "simulated": bool(settings.simulate_payment and source == "shop" and amount > 0),
        "message": f"已获得：{product.title}",
    }


async def order_public(session: AsyncSession, order: ProductOrder) -> dict:
    product = await session.get(Product, order.product_id)
    return {
        "id": order.id,
        "product_id": order.product_id,
        "product_title": product.title if product else "",
        "kind": product.kind if product else "",
        "amount_fen": order.amount_fen,
        "status": order.status,
        "source": order.source,
        "created_at": order.created_at,
        "paid_at": order.paid_at,
    }


async def user_entitlement_summary(session: AsyncSession, user_id: int) -> dict:
    now = time.time()
    rows = list(
        (
            await session.exec(
                select(Entitlement).where(
                    Entitlement.user_id == user_id,
                    Entitlement.status == "active",
                )
            )
        ).all()
    )
    remaining = 0
    sub_expire = 0.0
    pack_expire = 0.0
    for e in rows:
        if e.kind == "session_pack":
            remaining += max(0, e.remaining)
        elif e.kind == "subscription":
            if e.expire_ts >= now:
                if e.expire_ts > sub_expire:
                    sub_expire = e.expire_ts
            else:
                e.status = "expired"
        elif e.kind == "course_pack":
            if e.expire_ts >= now:
                if e.expire_ts > pack_expire:
                    pack_expire = e.expire_ts
            else:
                e.status = "expired"
    await session.flush()
    return {
        "session_remaining": remaining,
        "subscription_expire_ts": sub_expire or None,
        "subscription_active": bool(sub_expire and sub_expire >= now),
        "course_pack_expire_ts": pack_expire or None,
        "course_pack_active": bool(pack_expire and pack_expire >= now),
    }


async def list_user_entitlements(session: AsyncSession, user_id: int) -> list[dict]:
    now = time.time()
    rows = list(
        (
            await session.exec(
                select(Entitlement)
                .where(Entitlement.user_id == user_id)
                .order_by(Entitlement.id.desc())
            )
        ).all()
    )
    out: list[dict] = []
    for e in rows:
        product = await session.get(Product, e.product_id)
        status = e.status
        if status == "active" and e.kind in ("subscription", "course_pack") and e.expire_ts < now:
            status = "expired"
        out.append(
            {
                "id": e.id,
                "kind": e.kind,
                "status": status,
                "remaining": e.remaining,
                "expire_ts": e.expire_ts or None,
                "product_id": e.product_id,
                "product_title": product.title if product else "",
                "created_at": e.created_at,
            }
        )
    return out


async def admin_grant(
    session: AsyncSession, *, user_id: int, product_id: int, note: str = ""
) -> dict:
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "商品不存在")
    key = f"admin-{user_id}-{product_id}-{int(time.time() * 1000)}"
    result = await place_order(
        session,
        user_id=user_id,
        product_id=product_id,
        idempotency_key=key,
        source="admin",
        amount_override=0,
    )
    result["note"] = note
    return result


async def admin_revoke(session: AsyncSession, entitlement_id: int) -> Entitlement:
    ent = await session.get(Entitlement, entitlement_id)
    if ent is None:
        raise HTTPException(404, "权益不存在")
    if ent.status == "voided":
        return ent
    ent.status = "voided"
    ent.remaining = 0
    await session.commit()
    await session.refresh(ent)
    return ent


async def user_has_course_access(session: AsyncSession, user_id: int, course_id: int | None) -> bool:
    """课程套餐：空 course_ids = 全部课程；指定 id 列表则按课校验。"""
    now = time.time()
    ents = list(
        (
            await session.exec(
                select(Entitlement).where(
                    Entitlement.user_id == user_id,
                    Entitlement.kind == "course_pack",
                    Entitlement.status == "active",
                )
            )
        ).all()
    )
    for e in ents:
        if e.expire_ts < now:
            e.status = "expired"
            continue
        product = await session.get(Product, e.product_id)
        if product is None:
            continue
        ids = parse_course_ids(product.course_ids)
        if not ids:
            return True
        if course_id is not None and course_id in ids:
            return True
    await session.flush()
    return False


async def course_titles_for_product(session: AsyncSession, product: Product) -> list[str]:
    ids = parse_course_ids(product.course_ids)
    if not ids:
        return ["全部课程"]
    titles: list[str] = []
    for cid in ids:
        c = await session.get(Course, cid)
        if c and c.enabled:
            titles.append(c.title)
    return titles or [f"课程#{i}" for i in ids]


async def void_unused_order(session: AsyncSession, order_id: int) -> ProductOrder:
    """未消耗整单作废：收回剩余次数或未开始的订阅/套餐。"""
    order = await session.get(ProductOrder, order_id)
    if order is None:
        raise HTTPException(404, "订单不存在")
    if order.status not in ("paid", "pending_pay"):
        raise HTTPException(400, "当前状态不可作废")
    ents = list(
        (
            await session.exec(
                select(Entitlement).where(
                    Entitlement.order_id == order_id,
                    Entitlement.status == "active",
                )
            )
        ).all()
    )
    for e in ents:
        if e.kind == "session_pack":
            product = await session.get(Product, e.product_id)
            original = product.visit_count if product else e.remaining
            if e.remaining < original:
                raise HTTPException(400, "已使用的次卡不可整单作废")
        e.status = "voided"
        e.remaining = 0
    order.status = "voided"
    await session.commit()
    await session.refresh(order)
    return order


async def ensure_demo_products(session: AsyncSession) -> None:
    existing = (await session.exec(select(Product).limit(1))).first()
    if existing:
        return
    session.add(
        Product(
            kind="session_pack",
            title="单次体验",
            price_fen=3000,
            visit_count=1,
            sort_order=1,
        )
    )
    session.add(
        Product(
            kind="session_pack",
            title="次卡 5 次",
            price_fen=12000,
            visit_count=5,
            sort_order=2,
        )
    )
    session.add(
        Product(
            kind="subscription",
            title="月订阅",
            price_fen=29900,
            valid_days=30,
            daily_visits=1,
            sort_order=10,
        )
    )
    session.add(
        Product(
            kind="course_pack",
            title="全课程月卡",
            price_fen=9900,
            valid_days=30,
            course_ids="[]",
            sort_order=20,
        )
    )
    await session.commit()
