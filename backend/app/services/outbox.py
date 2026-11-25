from __future__ import annotations

import json
import time

from loguru import logger
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import Booking, NotifyOutbox, User
from app.services import site_settings as settings_svc
from app.services.site_settings import local_dt


def subscribe_tmpl_ids() -> dict[str, str]:
    return {
        "booking_confirm": (settings.subscribe_tmpl_booking_confirm or "").strip(),
        "class_soon": (settings.subscribe_tmpl_class_soon or "").strip(),
    }


def public_subscribe_tmpl_ids() -> list[str]:
    """小程序 requestSubscribeMessage 用的非空模板 ID 列表（最多 2）。"""
    ids = subscribe_tmpl_ids()
    out = []
    for key in ("booking_confirm", "class_soon"):
        tid = ids.get(key) or ""
        if tid:
            out.append(tid)
    return out[:3]


async def enqueue(
    session: AsyncSession,
    *,
    user_id: int,
    template_key: str,
    ref_type: str,
    ref_id: str,
    payload: dict | None = None,
) -> NotifyOutbox | None:
    """唯一键冲突则忽略，返回 None。无模板时仍入库 status=skipped。"""
    tmpl = subscribe_tmpl_ids().get(template_key) or ""
    status = "queued" if tmpl else "skipped"
    row = NotifyOutbox(
        user_id=user_id,
        template_key=template_key,
        ref_type=ref_type,
        ref_id=str(ref_id),
        payload=json.dumps(payload or {}, ensure_ascii=False),
        status=status,
    )
    session.add(row)
    try:
        await session.commit()
        await session.refresh(row)
        return row
    except IntegrityError:
        await session.rollback()
        return None


async def enqueue_booking_confirm(
    session: AsyncSession,
    booking: Booking,
    accepted_keys: list[str] | None = None,
) -> None:
    """仅当用户 accept 了 booking_confirm（或未传授权列表且有模板）时入站。"""
    keys = accepted_keys
    if keys is not None and "booking_confirm" not in keys:
        return
    start = local_dt(booking.start_ts).strftime("%Y-%m-%d %H:%M")
    await enqueue(
        session,
        user_id=booking.user_id,
        template_key="booking_confirm",
        ref_type="booking",
        ref_id=str(booking.id or booking.order_id),
        payload={
            "order_id": booking.order_id,
            "start": start,
            "minutes": booking.minutes,
            "status": booking.status,
        },
    )


async def enqueue_class_soon(session: AsyncSession) -> int:
    """开课前 notify_before_minutes：为 booked/active 入站 class_soon（唯一键去重）。"""
    cfg = await settings_svc.get_or_create(session)
    before = max(0, int(cfg.notify_before_minutes)) * 60
    now = time.time()
    window_end = now + before
    result = await session.exec(
        select(Booking).where(
            col(Booking.status).in_(["booked", "active"]),
            Booking.start_ts >= now,
            Booking.start_ts <= window_end,
        )
    )
    n = 0
    for booking in result.all():
        start = local_dt(booking.start_ts).strftime("%Y-%m-%d %H:%M")
        row = await enqueue(
            session,
            user_id=booking.user_id,
            template_key="class_soon",
            ref_type="booking",
            ref_id=str(booking.id or booking.order_id),
            payload={
                "order_id": booking.order_id,
                "start": start,
                "minutes": booking.minutes,
            },
        )
        if row is not None:
            n += 1
    return n


async def flush_queued(session: AsyncSession, limit: int = 50) -> int:
    """尝试下发 queued；无 appid/secret/模板则改 skipped。真实微信发送本轮可跳过。"""
    result = await session.exec(
        select(NotifyOutbox).where(NotifyOutbox.status == "queued").limit(limit)
    )
    sent = 0
    ids = subscribe_tmpl_ids()
    has_creds = bool(settings.wechat_appid and settings.wechat_secret)
    for row in result.all():
        tmpl = ids.get(row.template_key) or ""
        if not tmpl or not has_creds:
            row.status = "skipped"
            continue
        # 生产可在此调微信 subscribeMessage.send；本轮无完整 openid 模板数据映射时记 skipped
        user = await session.get(User, row.user_id)
        if user is None or not user.openid:
            row.status = "skipped"
            continue
        try:
            from app.services.wechat import send_subscribe_message

            ok = await send_subscribe_message(
                openid=user.openid,
                template_id=tmpl,
                data=json.loads(row.payload or "{}"),
                page="pages/orderList/orderList",
            )
            row.status = "sent" if ok else "skipped"
            if ok:
                sent += 1
        except Exception:
            logger.exception("订阅消息下发失败 outbox_id={}", row.id)
            row.status = "skipped"
    await session.commit()
    return sent
