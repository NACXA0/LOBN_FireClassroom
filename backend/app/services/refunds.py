from __future__ import annotations

import math
import time
import uuid

from fastapi import HTTPException
from sqlalchemy import or_
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import Entitlement, ProductOrder, RefundRequest
from app.services.payments import get_payment_port
from app.services.shop import read_snapshot
from app.services.site_settings import get_or_create, local_dt


def _fee_bp(percent: float) -> int:
    return max(0, int(round(float(percent) * 100)))


async def compute_auto_refund_fen(session: AsyncSession, order: ProductOrder) -> tuple[int | None, str]:
    """返回 (可退分, 说明)。None 表示需人工。"""
    if order.pay_status not in ("paid", "partial_refunded") and order.status != "paid":
        return None, "订单未支付"
    if order.amount_fen <= 0:
        return 0, "零元单无可退金额"
    remain_cap = max(0, order.amount_fen - int(order.refunded_fen or 0))
    if remain_cap <= 0:
        return 0, "已退完"

    snap = read_snapshot(order)
    kind = str(snap.get("kind") or "")
    ents = list(
        (
            await session.exec(
                select(Entitlement).where(
                    Entitlement.order_id == order.id,
                    Entitlement.status == "active",
                )
            )
        ).all()
    )
    site = await get_or_create(session)
    fee_pct = float(getattr(site, "refund_fee_percent", 0) or 0)
    fee_pct = min(100.0, max(0.0, fee_pct))

    raw: float | None = None
    note = ""
    if kind == "session_pack":
        total = int(snap.get("visit_count") or 0)
        if total <= 0:
            return None, "快照缺少次数，需人工"
        remaining = sum(max(0, e.remaining) for e in ents) if ents else 0
        raw = order.amount_fen * (remaining / total)
        note = f"剩余{remaining}/{total}次"
    elif kind in ("subscription", "course_pack"):
        days = int(snap.get("valid_days") or 0)
        if days <= 0 or not ents:
            return None, "无法按天计算，需人工"
        ent = ents[0]
        now = time.time()
        if ent.expire_ts <= now:
            raw = 0.0
            note = "已过期"
        else:
            # 从支付日起算已用天数
            start = order.paid_at or order.created_at
            used_days = max(0, (local_dt(now).date() - local_dt(start).date()).days)
            left = max(0, days - used_days)
            # 也可用 expire 剩余日历天
            left_by_expire = max(0, (local_dt(ent.expire_ts).date() - local_dt(now).date()).days)
            left = min(left, left_by_expire) if left_by_expire else left
            raw = order.amount_fen * (left / days)
            note = f"剩余约{left}/{days}天"
    else:
        return None, "未知商品类型，需人工"

    approved = int(math.floor(raw * (1.0 - fee_pct / 100.0)))
    approved = min(remain_cap, max(0, approved))
    if fee_pct:
        note = f"{note}；手续费{fee_pct:g}%"
    return approved, note


async def apply_entitlement_after_refund(
    session: AsyncSession, order: ProductOrder, *, full: bool
) -> None:
    ents = list(
        (
            await session.exec(
                select(Entitlement).where(
                    Entitlement.order_id == order.id,
                    Entitlement.status == "active",
                )
            )
        ).all()
    )
    snap = read_snapshot(order)
    kind = str(snap.get("kind") or "")
    for e in ents:
        if full:
            e.status = "voided"
            e.remaining = 0
            continue
        if kind == "session_pack":
            # 部分退：按已退比例压剩余次数
            total = max(1, int(snap.get("visit_count") or 1))
            keep_ratio = 1.0 - (order.refunded_fen / max(1, order.amount_fen))
            e.remaining = max(0, int(math.floor(total * keep_ratio)))
            if e.remaining <= 0:
                e.status = "exhausted"
        elif kind in ("subscription", "course_pack"):
            # 部分退：按比例缩短到期
            days = max(1, int(snap.get("valid_days") or 1))
            keep_ratio = 1.0 - (order.refunded_fen / max(1, order.amount_fen))
            keep_days = max(0, int(math.floor(days * keep_ratio)))
            start = order.paid_at or order.created_at
            e.expire_ts = (local_dt(start).timestamp()) + keep_days * 86400
            if e.expire_ts <= time.time():
                e.status = "expired"


async def request_refund(
    session: AsyncSession,
    *,
    order_id: int,
    user_id: int,
    reason: str = "",
) -> dict:
    order = await session.get(ProductOrder, order_id)
    if order is None or order.user_id != user_id:
        raise HTTPException(404, "订单不存在")
    if order.amount_fen <= 0:
        raise HTTPException(400, "零元单不可退款")
    if order.pay_status not in ("paid", "partial_refunded") and order.status != "paid":
        raise HTTPException(400, "订单未支付")

    open_req = (
        await session.exec(
            select(RefundRequest).where(
                RefundRequest.order_id == order_id,
                or_(
                    col(RefundRequest.status) == "requested",
                    col(RefundRequest.status) == "approved",
                    col(RefundRequest.status) == "refunding",
                ),
            )
        )
    ).first()
    if open_req:
        raise HTTPException(409, "已有处理中的退款申请")

    site = await get_or_create(session)
    auto_on = bool(getattr(site, "refund_auto_enabled", True))
    fee_pct = float(getattr(site, "refund_fee_percent", 0) or 0)
    computed, note = await compute_auto_refund_fen(session, order)
    fee_bp = _fee_bp(fee_pct)

    row = RefundRequest(
        order_id=order_id,
        user_id=user_id,
        reason=reason or "",
        requested_fen=computed if computed is not None else order.amount_fen - order.refunded_fen,
        approved_fen=computed if computed is not None else 0,
        fee_rate_bp=fee_bp,
        status="requested",
        mode="auto" if auto_on and computed is not None else "manual",
        staff_note=note,
    )
    session.add(row)
    await session.flush()

    if auto_on and computed is not None:
        return await execute_refund(session, row, approved_fen=computed, actor="system:auto")

    await session.commit()
    await session.refresh(row)
    return refund_public(row)


def refund_public(row: RefundRequest) -> dict:
    return {
        "id": row.id,
        "order_id": row.order_id,
        "user_id": row.user_id,
        "reason": row.reason,
        "requested_fen": row.requested_fen,
        "approved_fen": row.approved_fen,
        "fee_rate_bp": row.fee_rate_bp,
        "status": row.status,
        "mode": row.mode,
        "staff_note": row.staff_note,
        "out_refund_no": row.out_refund_no,
        "wx_refund_id": row.wx_refund_id,
        "error": row.error,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


async def staff_decide_refund(
    session: AsyncSession,
    refund_id: int,
    *,
    action: str,
    approved_fen: int | None = None,
    note: str = "",
    actor: str = "",
) -> dict:
    row = await session.get(RefundRequest, refund_id)
    if row is None:
        raise HTTPException(404, "退款单不存在")
    if row.status not in ("requested", "failed"):
        raise HTTPException(400, "当前状态不可操作")
    row.staff_actor = actor
    row.staff_note = (row.staff_note + "；" if row.staff_note else "") + (note or "")
    row.updated_at = time.time()
    if action == "reject":
        row.status = "rejected"
        await session.commit()
        return refund_public(row)
    if action != "approve":
        raise HTTPException(400, "action 须为 approve 或 reject")
    amount = approved_fen if approved_fen is not None else row.approved_fen or row.requested_fen
    return await execute_refund(session, row, approved_fen=amount, actor=actor)


async def execute_refund(
    session: AsyncSession,
    row: RefundRequest,
    *,
    approved_fen: int,
    actor: str = "",
) -> dict:
    order = await session.get(ProductOrder, row.order_id)
    if order is None:
        raise HTTPException(404, "订单不存在")
    cap = max(0, order.amount_fen - int(order.refunded_fen or 0))
    amount = min(cap, max(0, int(approved_fen)))
    if amount <= 0:
        raise HTTPException(400, "退款金额无效")

    out_refund_no = row.out_refund_no or f"RF{row.id or 0}{uuid.uuid4().hex[:10]}"
    row.out_refund_no = out_refund_no
    row.approved_fen = amount
    row.status = "refunding"
    row.mode = "manual" if actor and not actor.startswith("system:") else row.mode
    row.staff_actor = actor or row.staff_actor
    row.updated_at = time.time()
    order.pay_status = "refunding"
    order.status = "refunding"
    await session.flush()

    port = get_payment_port()
    notify = ""
    if settings.wechat_notify_base_url:
        notify = f"{settings.wechat_notify_base_url.rstrip('/')}/api/pay/notify/wechat-refund"
    try:
        result = await port.refund(
            out_trade_no=order.wx_out_trade_no or f"order-{order.id}",
            out_refund_no=out_refund_no,
            total_fen=order.amount_fen,
            refund_fen=amount,
            reason=row.reason or "用户退款",
            notify_url=notify,
        )
    except Exception as exc:
        row.status = "failed"
        row.error = str(exc)[:500]
        order.pay_status = "paid" if order.refunded_fen == 0 else "partial_refunded"
        order.status = "paid"
        await session.commit()
        raise HTTPException(502, f"退款渠道失败: {exc}") from exc

    row.wx_refund_id = result.refund_id
    if result.status in ("SUCCESS", "simulate"):
        await _finalize_refund_success(session, row, order, amount)
    else:
        # PROCESSING：留给对账
        row.status = "refunding"
        row.error = ""
        await session.commit()
    await session.refresh(row)
    return refund_public(row)


async def _finalize_refund_success(
    session: AsyncSession, row: RefundRequest, order: ProductOrder, amount: int
) -> None:
    order.refunded_fen = int(order.refunded_fen or 0) + amount
    full = order.refunded_fen >= order.amount_fen
    order.pay_status = "refunded" if full else "partial_refunded"
    order.status = "refunded" if full else "partial_refunded"
    row.status = "refunded"
    row.updated_at = time.time()
    await apply_entitlement_after_refund(session, order, full=full)
    await session.commit()


async def reconcile_refunds(session: AsyncSession) -> int:
    rows = list(
        (
            await session.exec(select(RefundRequest).where(RefundRequest.status == "refunding"))
        ).all()
    )
    port = get_payment_port()
    n = 0
    for row in rows:
        if not row.out_refund_no:
            continue
        result = await port.query_refund(out_refund_no=row.out_refund_no)
        if result and result.status == "SUCCESS":
            order = await session.get(ProductOrder, row.order_id)
            if order:
                await _finalize_refund_success(session, row, order, row.approved_fen)
                n += 1
    return n
