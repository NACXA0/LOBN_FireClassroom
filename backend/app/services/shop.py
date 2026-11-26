from __future__ import annotations

import json
import time
import uuid
from datetime import timedelta

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import Course, Entitlement, PaymentAttempt, Product, ProductOrder, User
from app.services.payments import get_payment_port
from app.services.site_settings import local_dt
from app.services.stores import dump_id_list, parse_id_list


def parse_course_ids(raw: str | list | None) -> list[int]:
    return parse_id_list(raw)


def dump_course_ids(ids: list[int] | None) -> str:
    return dump_id_list(ids)


def product_snapshot(p: Product) -> dict:
    return {
        "product_id": p.id,
        "kind": p.kind,
        "title": p.title,
        "price_fen": p.price_fen,
        "visit_count": p.visit_count,
        "valid_days": p.valid_days,
        "daily_visits": p.daily_visits,
        "course_ids": parse_course_ids(p.course_ids),
        "store_ids": parse_id_list(getattr(p, "store_ids", None)),
    }


def read_snapshot(order: ProductOrder) -> dict:
    raw = getattr(order, "snapshot_json", None) or "{}"
    try:
        data = json.loads(raw) if isinstance(raw, str) else {}
    except json.JSONDecodeError:
        data = {}
    return data if isinstance(data, dict) else {}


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
        "is_demo": bool(getattr(p, "is_demo", False)),
        "sort_order": p.sort_order,
    }


async def list_products(
    session: AsyncSession, *, enabled_only: bool = True, include_demo: bool = True
) -> list[Product]:
    q = select(Product)
    if enabled_only:
        q = q.where(Product.enabled == True)  # noqa: E712
    q = q.order_by(Product.sort_order, Product.id)
    rows = list((await session.exec(q)).all())
    if not include_demo:
        rows = [p for p in rows if not getattr(p, "is_demo", False)]
    return rows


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


def _grant_from_snapshot(user_id: int, order: ProductOrder, snap: dict) -> Entitlement:
    now = time.time()
    kind = str(snap.get("kind") or "session_pack")
    product_id = int(snap.get("product_id") or order.product_id)
    valid_days = int(snap.get("valid_days") or 0)
    visit_count = int(snap.get("visit_count") or 0)
    if kind == "subscription":
        expire = (local_dt(now) + timedelta(days=max(1, valid_days))).timestamp()
        return Entitlement(
            user_id=user_id,
            product_id=product_id,
            order_id=order.id or 0,
            kind="subscription",
            remaining=0,
            expire_ts=expire,
            status="active",
        )
    if kind == "course_pack":
        expire = (local_dt(now) + timedelta(days=max(1, valid_days))).timestamp()
        return Entitlement(
            user_id=user_id,
            product_id=product_id,
            order_id=order.id or 0,
            kind="course_pack",
            remaining=0,
            expire_ts=expire,
            status="active",
        )
    expire = 0.0
    if valid_days > 0:
        expire = (local_dt(now) + timedelta(days=max(1, valid_days))).timestamp()
    return Entitlement(
        user_id=user_id,
        product_id=product_id,
        order_id=order.id or 0,
        kind="session_pack",
        remaining=max(1, visit_count),
        expire_ts=expire,
        status="active",
    )


async def _grant_entitlement(
    session: AsyncSession, *, user_id: int, product: Product | None, order: ProductOrder
) -> Entitlement:
    snap = read_snapshot(order)
    if not snap and product is not None:
        snap = product_snapshot(product)
        order.snapshot_json = json.dumps(snap, ensure_ascii=False)
    if getattr(order, "entitlement_granted", False):
        existing = (
            await session.exec(select(Entitlement).where(Entitlement.order_id == order.id))
        ).first()
        if existing:
            return existing
    ent = _grant_from_snapshot(user_id, order, snap)
    session.add(ent)
    order.entitlement_granted = True
    await session.flush()
    return ent


async def mark_order_paid(
    session: AsyncSession,
    order: ProductOrder,
    *,
    transaction_id: str = "",
    out_trade_no: str = "",
) -> Entitlement:
    """支付成功（回调/查单/0 元/模拟）：幂等发权益。"""
    if order.pay_status in ("refunded", "partial_refunded", "closed"):
        raise HTTPException(400, "订单不可支付")
    if order.status == "paid" and order.entitlement_granted:
        ent = (await session.exec(select(Entitlement).where(Entitlement.order_id == order.id))).first()
        if ent:
            return ent
    order.status = "paid"
    order.pay_status = "paid"
    order.paid_at = order.paid_at or time.time()
    if transaction_id:
        order.wx_transaction_id = transaction_id
    if out_trade_no:
        order.wx_out_trade_no = out_trade_no
    product = await session.get(Product, order.product_id)
    return await _grant_entitlement(session, user_id=order.user_id, product=product, order=order)


def _new_out_trade_no(order_id: int) -> str:
    return f"PO{order_id}T{int(time.time())}{uuid.uuid4().hex[:6]}"


async def place_order(
    session: AsyncSession,
    *,
    user_id: int,
    product_id: int,
    idempotency_key: str,
    source: str = "shop",
    voucher_id: int | None = None,
    amount_override: int | None = None,
    openid: str = "",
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
    snap = product_snapshot(product)
    order = ProductOrder(
        user_id=user_id,
        product_id=product_id,
        amount_fen=amount,
        status="pending_pay",
        pay_status="unpaid",
        idempotency_key=idempotency_key,
        source=source,
        voucher_id=voucher_id,
        snapshot_json=json.dumps(snap, ensure_ascii=False),
    )
    session.add(order)
    await session.flush()

    # 0 元 / 管理发放 / 活动：直接发权益
    if amount <= 0 or source in ("admin", "campaign"):
        ent = await mark_order_paid(session, order)
        await session.commit()
        await session.refresh(order)
        return {
            **(await order_public(session, order)),
            "entitlement_id": ent.id,
            "need_pay": False,
            "simulated": False,
            "message": f"已获得：{snap.get('title') or product.title}",
        }

    # 开发模拟：走同一 mark_order_paid，免调微信
    if settings.simulate_payment and not settings.is_prod:
        out_trade_no = _new_out_trade_no(order.id or 0)
        attempt = PaymentAttempt(
            order_id=order.id or 0,
            out_trade_no=out_trade_no,
            prepay_id=f"sim_{out_trade_no}",
            status="paid",
            channel="simulate",
        )
        session.add(attempt)
        order.pay_status = "paying"
        order.wx_out_trade_no = out_trade_no
        ent = await mark_order_paid(
            session, order, transaction_id=f"sim_tx_{out_trade_no}", out_trade_no=out_trade_no
        )
        await session.commit()
        await session.refresh(order)
        return {
            **(await order_public(session, order)),
            "entitlement_id": ent.id,
            "need_pay": False,
            "simulated": True,
            "message": f"已获得：{snap.get('title') or product.title}",
        }

    # 正式：预下单，待回调
    pay = await start_payment(session, order, openid=openid)
    await session.commit()
    await session.refresh(order)
    return {
        **(await order_public(session, order)),
        "need_pay": True,
        "pay": pay,
        "simulated": False,
        "message": "请完成支付",
    }


async def start_payment(session: AsyncSession, order: ProductOrder, *, openid: str = "") -> dict:
    if order.amount_fen <= 0:
        raise HTTPException(400, "零元单无需支付")
    if order.pay_status in ("paid", "refunded", "partial_refunded"):
        raise HTTPException(400, "订单已支付或已退款")
    if not openid:
        user = await session.get(User, order.user_id)
        openid = (user.openid if user else "") or ""
    if not openid:
        raise HTTPException(400, "缺少用户 openid，无法拉起支付")

    out_trade_no = _new_out_trade_no(order.id or 0)
    snap = read_snapshot(order)
    port = get_payment_port()
    notify = f"{settings.wechat_notify_base_url.rstrip('/')}/api/pay/notify/wechat"
    result = await port.create_jsapi_prepay(
        out_trade_no=out_trade_no,
        amount_fen=order.amount_fen,
        description=str(snap.get("title") or f"订单{order.id}"),
        openid=openid,
        notify_url=notify,
    )
    attempt = PaymentAttempt(
        order_id=order.id or 0,
        out_trade_no=out_trade_no,
        prepay_id=result.prepay_id,
        status="prepay",
        channel=result.channel,
    )
    session.add(attempt)
    order.pay_status = "paying"
    order.wx_out_trade_no = out_trade_no
    order.status = "pending_pay"
    await session.flush()
    return {"out_trade_no": out_trade_no, "channel": result.channel, "pay_params": result.pay_params}


async def order_public(session: AsyncSession, order: ProductOrder) -> dict:
    snap = read_snapshot(order)
    product = await session.get(Product, order.product_id)
    title = snap.get("title") or (product.title if product else "")
    kind = snap.get("kind") or (product.kind if product else "")
    return {
        "id": order.id,
        "product_id": order.product_id,
        "product_title": title,
        "kind": kind,
        "amount_fen": order.amount_fen,
        "refunded_fen": getattr(order, "refunded_fen", 0) or 0,
        "status": order.status,
        "pay_status": getattr(order, "pay_status", "") or "",
        "source": order.source,
        "snapshot": snap,
        "wx_out_trade_no": getattr(order, "wx_out_trade_no", "") or "",
        "wx_transaction_id": getattr(order, "wx_transaction_id", "") or "",
        "entitlement_granted": bool(getattr(order, "entitlement_granted", False)),
        "created_at": order.created_at,
        "paid_at": order.paid_at,
        "closed_at": getattr(order, "closed_at", 0) or 0,
    }


def _summarize_entitlements(rows: list, now: float) -> dict:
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
    return {
        "session_remaining": remaining,
        "subscription_expire_ts": sub_expire or None,
        "subscription_active": bool(sub_expire and sub_expire >= now),
        "course_pack_expire_ts": pack_expire or None,
        "course_pack_active": bool(pack_expire and pack_expire >= now),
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
    summary = _summarize_entitlements(rows, now)
    await session.flush()
    return summary


async def users_entitlement_summaries(session: AsyncSession, user_ids: list[int]) -> dict[int, dict]:
    """批量汇总权益，避免 list_users N+1。"""
    empty = {
        "session_remaining": 0,
        "subscription_expire_ts": None,
        "subscription_active": False,
        "course_pack_expire_ts": None,
        "course_pack_active": False,
    }
    if not user_ids:
        return {}
    now = time.time()
    rows = list(
        (
            await session.exec(
                select(Entitlement).where(
                    Entitlement.user_id.in_(user_ids),  # type: ignore[attr-defined]
                    Entitlement.status == "active",
                )
            )
        ).all()
    )
    by_user: dict[int, list] = {uid: [] for uid in user_ids}
    for e in rows:
        by_user.setdefault(int(e.user_id), []).append(e)
    out: dict[int, dict] = {}
    for uid, ents in by_user.items():
        out[uid] = _summarize_entitlements(ents, now) if ents else dict(empty)
    await session.flush()
    return out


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
        order = await session.get(ProductOrder, e.order_id)
        snap = read_snapshot(order) if order else {}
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
                "product_title": snap.get("title") or (product.title if product else ""),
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
        order = await session.get(ProductOrder, e.order_id)
        snap = read_snapshot(order) if order else {}
        ids = snap.get("course_ids")
        if ids is None:
            product = await session.get(Product, e.product_id)
            ids = parse_course_ids(product.course_ids) if product else []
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
    snap = read_snapshot(order)
    for e in ents:
        if e.kind == "session_pack":
            original = int(snap.get("visit_count") or 0)
            if not original:
                product = await session.get(Product, e.product_id)
                original = product.visit_count if product else e.remaining
            if e.remaining < original:
                raise HTTPException(400, "已使用的次卡不可整单作废")
        e.status = "voided"
        e.remaining = 0
    order.status = "voided"
    order.pay_status = "closed"
    order.closed_at = time.time()
    await session.commit()
    await session.refresh(order)
    return order


async def ensure_demo_products(session: AsyncSession) -> None:
    existing = (await session.exec(select(Product).where(Product.is_demo == True).limit(1))).first()  # noqa: E712
    if existing:
        return
    any_p = (await session.exec(select(Product).limit(1))).first()
    if any_p and not getattr(any_p, "is_demo", False):
        # 已有非示例商品则不强制注入
        return
    if any_p:
        return
    demos = [
        Product(
            kind="session_pack",
            title="【示例】单次体验",
            price_fen=3000,
            visit_count=1,
            sort_order=1,
            is_demo=True,
        ),
        Product(
            kind="session_pack",
            title="【示例】天卡 5 次",
            price_fen=12000,
            visit_count=5,
            sort_order=2,
            is_demo=True,
        ),
        Product(
            kind="subscription",
            title="【示例】月订阅",
            price_fen=29900,
            valid_days=30,
            daily_visits=1,
            sort_order=10,
            is_demo=True,
        ),
        Product(
            kind="course_pack",
            title="【示例】全课程月卡",
            price_fen=9900,
            valid_days=30,
            course_ids="[]",
            sort_order=20,
            is_demo=True,
        ),
    ]
    for p in demos:
        session.add(p)
    await session.commit()
