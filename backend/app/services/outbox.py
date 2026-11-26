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
        # 可选：后台配置同名字段后再启用；未配置时入站即 skipped
        "wrong_remind": (getattr(settings, "subscribe_tmpl_wrong_remind", "") or "").strip(),
        "weekly_summary": (getattr(settings, "subscribe_tmpl_weekly_summary", "") or "").strip(),
    }


_PAGE_BY_TMPL = {
    "booking_confirm": "pages/index/index",
    "class_soon": "pages/index/index",
    "wrong_remind": "pages/user/user",
    "weekly_summary": "packageLearn/weekly/weekly",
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


async def enqueue_batch(
    session: AsyncSession,
    rows: list[NotifyOutbox],
) -> int:
    """一次事务写入多行；唯一键冲突逐条跳过。"""
    if not rows:
        return 0
    n = 0
    for row in rows:
        session.add(row)
        try:
            await session.flush()
            n += 1
        except IntegrityError:
            await session.rollback()
            # 回滚后需重新加入后续行的会话状态：改用逐条 commit 兜底
            for leftover in rows[n:]:
                session.add(leftover)
                try:
                    await session.commit()
                    n += 1
                except IntegrityError:
                    await session.rollback()
            return n
    await session.commit()
    return n


async def enqueue_wrong_and_weekly(session: AsyncSession) -> int:
    """错题 3 天未复习、周日周报：按主键分批入站（无模板则 skipped）。"""
    from app.models import QuizAttempt, User
    from app.services import learn as learn_svc

    n = 0
    now = time.time()
    loc = local_dt(now)
    tmpl_ids = subscribe_tmpl_ids()

    if loc.weekday() == 6 and 18 <= loc.hour < 22:
        day_key = loc.strftime("%Y%m%d")
        last_id = 0
        while True:
            users = list(
                (
                    await session.exec(
                        select(User).where(User.id > last_id).order_by(User.id).limit(200)
                    )
                ).all()
            )
            if not users:
                break
            last_id = int(users[-1].id or last_id)
            batch: list[NotifyOutbox] = []
            for u in users:
                if not u.id:
                    continue
                status = "queued" if tmpl_ids.get("weekly_summary") else "skipped"
                batch.append(
                    NotifyOutbox(
                        user_id=u.id,
                        template_key="weekly_summary",
                        ref_type="weekly",
                        ref_id=day_key,
                        payload='{"title":"本周学习周报","hint":"打开查看进步"}',
                        status=status,
                    )
                )
            n += await enqueue_batch(session, batch)

    cutoff = now - 3 * 86400
    # 只拉近 30 天且按用户聚合；限制扫描量
    attempts = list(
        (
            await session.exec(
                select(QuizAttempt)
                .where(QuizAttempt.created_at >= now - 30 * 86400)
                .order_by(QuizAttempt.id.desc())
                .limit(2000)
            )
        ).all()
    )
    by_user: dict[int, list] = {}
    for a in attempts:
        by_user.setdefault(a.user_id, []).append(a)
    batch: list[NotifyOutbox] = []
    for uid, atts in by_user.items():
        atts.sort(key=lambda x: x.created_at)
        _, _, latest = learn_svc._collect_question_stats(atts)  # noqa: SLF001
        for qid, st in latest.items():
            if st.get("correct"):
                continue
            at = float(st.get("at") or 0)
            if at and at <= cutoff:
                status = "queued" if tmpl_ids.get("wrong_remind") else "skipped"
                batch.append(
                    NotifyOutbox(
                        user_id=uid,
                        template_key="wrong_remind",
                        ref_type="question",
                        ref_id=str(qid),
                        payload='{"title":"错题待复习","hint":"打开错题本继续"}',
                        status=status,
                    )
                )
                break
        if len(batch) >= 200:
            n += await enqueue_batch(session, batch)
            batch = []
    if batch:
        n += await enqueue_batch(session, batch)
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
                page=_PAGE_BY_TMPL.get(row.template_key, "pages/user/user"),
            )
            row.status = "sent" if ok else "skipped"
            if ok:
                sent += 1
        except Exception:
            logger.exception("订阅消息下发失败 outbox_id={}", row.id)
            row.status = "skipped"
    await session.commit()
    return sent
