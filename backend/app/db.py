from __future__ import annotations

from collections.abc import AsyncGenerator

from loguru import logger
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import Room

_engine = None
_session_factory = None

_ROOM_EXTRA_COLS = {
    "gate_connected": "INTEGER NOT NULL DEFAULT 0",
    "gate_status": "TEXT NOT NULL DEFAULT 'disconnected'",
    "gate_updated_at": "REAL NOT NULL DEFAULT 0",
    "inner_status": "TEXT NOT NULL DEFAULT 'unknown'",
    "inner_updated_at": "REAL NOT NULL DEFAULT 0",
}

_SITE_EXTRA_COLS = {
    "weekday_mask": "INTEGER NOT NULL DEFAULT 127",
    "slot_minutes": "INTEGER NOT NULL DEFAULT 30",
    "min_notice_minutes": "INTEGER NOT NULL DEFAULT 30",
    "max_advance_days": "INTEGER NOT NULL DEFAULT 14",
    "buffer_minutes": "INTEGER NOT NULL DEFAULT 0",
    "max_bookings_per_day": "INTEGER NOT NULL DEFAULT 0",
    "cancel_min_notice_minutes": "INTEGER NOT NULL DEFAULT 60",
    "booking_requires_confirm": "INTEGER NOT NULL DEFAULT 0",
    "allowed_durations": "TEXT NOT NULL DEFAULT '30,60,90,120'",
    "notify_before_minutes": "INTEGER NOT NULL DEFAULT 30",
    "wecom_notify_bookings": "INTEGER NOT NULL DEFAULT 0",
    "wecom_webhook": "TEXT NOT NULL DEFAULT ''",
    "display_name": "TEXT NOT NULL DEFAULT '消防教室'",
    "welcome_message": "TEXT NOT NULL DEFAULT ''",
    "invoice_title": "TEXT NOT NULL DEFAULT ''",
    "invoice_tax_no": "TEXT NOT NULL DEFAULT ''",
    "pir_assist_enabled": "INTEGER NOT NULL DEFAULT 1",
    "button_assist_enabled": "INTEGER NOT NULL DEFAULT 1",
    "emergency_phone": "TEXT NOT NULL DEFAULT ''",
    "default_shift_capacity": "INTEGER NOT NULL DEFAULT 12",
    "pending_confirm_ttl_sec": "INTEGER NOT NULL DEFAULT 900",
    "wifi_ssid": "TEXT NOT NULL DEFAULT ''",
    "wifi_password": "TEXT NOT NULL DEFAULT ''",
    "wifi_connect_enabled": "INTEGER NOT NULL DEFAULT 0",
    "service_phones": "TEXT NOT NULL DEFAULT '[]'",
    "printer_enabled": "INTEGER NOT NULL DEFAULT 0",
    "rank_enabled": "INTEGER NOT NULL DEFAULT 1",
    "points_enabled": "INTEGER NOT NULL DEFAULT 1",
    "points_per_hour": "INTEGER NOT NULL DEFAULT 1",
    "session_valid_hours": "INTEGER NOT NULL DEFAULT 0",
    "address": "TEXT NOT NULL DEFAULT ''",
    "address_short": "TEXT NOT NULL DEFAULT ''",
    "latitude": "REAL NOT NULL DEFAULT 0",
    "longitude": "REAL NOT NULL DEFAULT 0",
    "service_qr_url": "TEXT NOT NULL DEFAULT ''",
    "guide_body": "TEXT NOT NULL DEFAULT '[]'",
    "features_version": "INTEGER NOT NULL DEFAULT 1",
    "refund_auto_enabled": "INTEGER NOT NULL DEFAULT 1",
    "refund_fee_percent": "REAL NOT NULL DEFAULT 0",
}

_PRODUCT_EXTRA_COLS = {
    "course_ids": "TEXT NOT NULL DEFAULT '[]'",
    "store_ids": "TEXT NOT NULL DEFAULT '[]'",
    "is_demo": "INTEGER NOT NULL DEFAULT 0",
}

_PRODUCT_ORDER_EXTRA_COLS = {
    "refunded_fen": "INTEGER NOT NULL DEFAULT 0",
    "pay_status": "TEXT NOT NULL DEFAULT 'unpaid'",
    "snapshot_json": "TEXT NOT NULL DEFAULT '{}'",
    "wx_out_trade_no": "TEXT NOT NULL DEFAULT ''",
    "wx_transaction_id": "TEXT NOT NULL DEFAULT ''",
    "entitlement_granted": "INTEGER NOT NULL DEFAULT 0",
    "closed_at": "REAL NOT NULL DEFAULT 0",
}

_SITE_COMMERCE_COLS = {
    "refund_auto_enabled": "INTEGER NOT NULL DEFAULT 1",
    "refund_fee_percent": "REAL NOT NULL DEFAULT 0",
}

_INVOICE_EXTRA_COLS = {
    "ref_type": "TEXT NOT NULL DEFAULT 'booking'",
    "ref_id": "TEXT NOT NULL DEFAULT ''",
}

_BOOKING_EXTRA_COLS = {
    "pay_kind": "TEXT NOT NULL DEFAULT 'legacy_minutes'",
    "entitlement_id": "INTEGER",
    "visit_window_id": "INTEGER",
}

_VOUCHER_EXTRA_COLS = {
    "product_id": "INTEGER",
    "grant_kind": "TEXT NOT NULL DEFAULT 'product'",
}

_COUPON_EXTRA_COLS = {
    "product_id": "INTEGER",
    "grant_mode": "TEXT NOT NULL DEFAULT 'code'",
    "calendar_md": "TEXT NOT NULL DEFAULT ''",
    "last_granted_day": "TEXT NOT NULL DEFAULT ''",
    "invite_reward_invitee": "INTEGER NOT NULL DEFAULT 0",
    "invitee_product_id": "INTEGER",
    "is_demo": "INTEGER NOT NULL DEFAULT 0",
}

_USER_INVITE_COLS = {
    "invite_code": "TEXT NOT NULL DEFAULT ''",
    "invited_by_user_id": "INTEGER",
}

_DOOR_REQ_EXTRA_COLS = {
    "result": "TEXT NOT NULL DEFAULT ''",
    "command_id": "TEXT NOT NULL DEFAULT ''",
    "passage_people": "INTEGER NOT NULL DEFAULT 0",
    "passage_strangers": "INTEGER NOT NULL DEFAULT 0",
    "target": "TEXT NOT NULL DEFAULT 'gate'",
}

_USER_EXTRA_COLS = {
    "avatar_url": "TEXT NOT NULL DEFAULT ''",
    "invite_code": "TEXT NOT NULL DEFAULT ''",
    "invited_by_user_id": "INTEGER",
}

_STORE_EXTRA_COLS = {
    "hmac_secret": "TEXT NOT NULL DEFAULT ''",
    "gate_tap": "INTEGER NOT NULL DEFAULT 1",
    "gate_sense": "INTEGER NOT NULL DEFAULT 0",
    "gate_op": "TEXT NOT NULL DEFAULT 'or'",
    "inner_tap": "INTEGER NOT NULL DEFAULT 0",
    "inner_sense": "INTEGER NOT NULL DEFAULT 1",
    "inner_op": "TEXT NOT NULL DEFAULT 'or'",
}

_FACE_EXTRA_COLS = {
    "store_id": "INTEGER NOT NULL DEFAULT 1",
}

_PRINT_EXTRA_COLS = {
    "store_id": "INTEGER NOT NULL DEFAULT 1",
}

_TEACHER_EXTRA_COLS = {
    "phone": "TEXT NOT NULL DEFAULT ''",
    "subjects": "TEXT NOT NULL DEFAULT ''",
    "grade": "TEXT NOT NULL DEFAULT '讲师'",
    "status": "TEXT NOT NULL DEFAULT 'active'",
}


def _url() -> str:
    path = settings.data_path() / "classroom.sqlite3"
    return f"sqlite+aiosqlite:///{path}"


def get_engine():
    global _engine, _session_factory
    if _engine is None:
        _engine = create_async_engine(
            _url(),
            echo=False,
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        _session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
    return _engine


def session_factory():
    get_engine()
    assert _session_factory is not None
    return _session_factory


async def _migrate_sqlite(conn) -> None:
    await conn.execute(text("PRAGMA journal_mode=WAL"))
    await conn.execute(text("PRAGMA synchronous=NORMAL"))
    await conn.execute(text("PRAGMA busy_timeout=30000"))
    await conn.execute(text("PRAGMA temp_store=MEMORY"))
    # 增量列（旧库 create_all 不会加字段）
    rows = await conn.execute(text("PRAGMA table_info(room)"))
    existing = {r[1] for r in rows.fetchall()}
    for col, ddl in _ROOM_EXTRA_COLS.items():
        if col not in existing:
            await conn.execute(text(f"ALTER TABLE room ADD COLUMN {col} {ddl}"))
            logger.info("迁移: room.{} 已添加", col)

    # sitesettings 表可能已由旧版创建_all 建出，补新列
    try:
        srows = await conn.execute(text("PRAGMA table_info(sitesettings)"))
        sexisting = {r[1] for r in srows.fetchall()}
        if sexisting:
            for col, ddl in _SITE_EXTRA_COLS.items():
                if col not in sexisting:
                    await conn.execute(text(f"ALTER TABLE sitesettings ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: sitesettings.{} 已添加", col)
    except Exception:
        logger.exception("sitesettings 迁移跳过")

    try:
        drows = await conn.execute(text("PRAGMA table_info(dooropenrequest)"))
        dexisting = {r[1] for r in drows.fetchall()}
        if dexisting:
            for col, ddl in _DOOR_REQ_EXTRA_COLS.items():
                if col not in dexisting:
                    await conn.execute(text(f"ALTER TABLE dooropenrequest ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: dooropenrequest.{} 已添加", col)
    except Exception:
        logger.exception("dooropenrequest 迁移跳过")

    try:
        urows = await conn.execute(text("PRAGMA table_info(user)"))
        uexisting = {r[1] for r in urows.fetchall()}
        if uexisting:
            for col, ddl in _USER_EXTRA_COLS.items():
                if col not in uexisting:
                    await conn.execute(text(f"ALTER TABLE user ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: user.{} 已添加", col)
    except Exception:
        logger.exception("user 迁移跳过")

    try:
        brows = await conn.execute(text("PRAGMA table_info(booking)"))
        bexisting = {r[1] for r in brows.fetchall()}
        if bexisting:
            for col, ddl in _BOOKING_EXTRA_COLS.items():
                if col not in bexisting:
                    await conn.execute(text(f"ALTER TABLE booking ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: booking.{} 已添加", col)
    except Exception:
        logger.exception("booking 迁移跳过")

    try:
        vrows = await conn.execute(text("PRAGMA table_info(voucher)"))
        vexisting = {r[1] for r in vrows.fetchall()}
        if vexisting:
            for col, ddl in _VOUCHER_EXTRA_COLS.items():
                if col not in vexisting:
                    await conn.execute(text(f"ALTER TABLE voucher ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: voucher.{} 已添加", col)
    except Exception:
        logger.exception("voucher 迁移跳过")

    try:
        prows = await conn.execute(text("PRAGMA table_info(product)"))
        pexisting = {r[1] for r in prows.fetchall()}
        if pexisting:
            for col, ddl in _PRODUCT_EXTRA_COLS.items():
                if col not in pexisting:
                    await conn.execute(text(f"ALTER TABLE product ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: product.{} 已添加", col)
    except Exception:
        logger.exception("product 迁移跳过")

    try:
        srows = await conn.execute(text("PRAGMA table_info(store)"))
        sexisting = {r[1] for r in srows.fetchall()}
        if sexisting:
            for col, ddl in _STORE_EXTRA_COLS.items():
                if col not in sexisting:
                    await conn.execute(text(f"ALTER TABLE store ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: store.{} 已添加", col)
    except Exception:
        logger.exception("store 迁移跳过")

    try:
        frows = await conn.execute(text("PRAGMA table_info(facestaging)"))
        fexisting = {r[1] for r in frows.fetchall()}
        if fexisting:
            for col, ddl in _FACE_EXTRA_COLS.items():
                if col not in fexisting:
                    await conn.execute(text(f"ALTER TABLE facestaging ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: facestaging.{} 已添加", col)
    except Exception:
        logger.exception("facestaging 迁移跳过")

    try:
        pjrows = await conn.execute(text("PRAGMA table_info(printjob)"))
        pjexisting = {r[1] for r in pjrows.fetchall()}
        if pjexisting:
            for col, ddl in _PRINT_EXTRA_COLS.items():
                if col not in pjexisting:
                    await conn.execute(text(f"ALTER TABLE printjob ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: printjob.{} 已添加", col)
    except Exception:
        logger.exception("printjob 迁移跳过")

    try:
        crows = await conn.execute(text("PRAGMA table_info(coupon)"))
        cexisting = {r[1] for r in crows.fetchall()}
        if cexisting:
            for col, ddl in _COUPON_EXTRA_COLS.items():
                if col not in cexisting:
                    await conn.execute(text(f"ALTER TABLE coupon ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: coupon.{} 已添加", col)
    except Exception:
        logger.exception("coupon 迁移跳过")

    try:
        porows = await conn.execute(text("PRAGMA table_info(productorder)"))
        poexisting = {r[1] for r in porows.fetchall()}
        if poexisting:
            for col, ddl in _PRODUCT_ORDER_EXTRA_COLS.items():
                if col not in poexisting:
                    await conn.execute(text(f"ALTER TABLE productorder ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: productorder.{} 已添加", col)
            # 历史已支付单补齐 pay_status / entitlement_granted
            await conn.execute(
                text(
                    "UPDATE productorder SET pay_status='paid', entitlement_granted=1 "
                    "WHERE status='paid' AND (pay_status='' OR pay_status='unpaid')"
                )
            )
    except Exception:
        logger.exception("productorder 迁移跳过")

    try:
        irows = await conn.execute(text("PRAGMA table_info(invoicerequest)"))
        iexisting = {r[1] for r in irows.fetchall()}
        if iexisting:
            for col, ddl in _INVOICE_EXTRA_COLS.items():
                if col not in iexisting:
                    await conn.execute(text(f"ALTER TABLE invoicerequest ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: invoicerequest.{} 已添加", col)
            await conn.execute(
                text(
                    "UPDATE invoicerequest SET ref_type='booking', ref_id=order_id "
                    "WHERE ref_id='' OR ref_id IS NULL"
                )
            )
    except Exception:
        logger.exception("invoicerequest 迁移跳过")

    try:
        trows = await conn.execute(text("PRAGMA table_info(teacher)"))
        texisting = {r[1] for r in trows.fetchall()}
        if texisting:
            for col, ddl in _TEACHER_EXTRA_COLS.items():
                if col not in texisting:
                    await conn.execute(text(f"ALTER TABLE teacher ADD COLUMN {col} {ddl}"))
                    logger.info("迁移: teacher.{} 已添加", col)
    except Exception:
        logger.exception("teacher 迁移跳过")

    # 订阅出站唯一键（旧库 create_all 后补索引）
    try:
        await conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_notify_outbox_dedupe "
                "ON notifyoutbox (user_id, template_key, ref_type, ref_id)"
            )
        )
    except Exception:
        logger.exception("notifyoutbox 唯一索引迁移跳过")

    for ddl in (
        "CREATE INDEX IF NOT EXISTS ix_booking_room_status_start ON booking (room_id, status, start_ts)",
        "CREATE INDEX IF NOT EXISTS ix_booking_end_ts ON booking (end_ts)",
        "CREATE INDEX IF NOT EXISTS ix_booking_start_ts ON booking (start_ts)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_staff_private_note "
        "ON staffprivatenote (author_key, subject_type, subject_id)",
    ):
        try:
            await conn.execute(text(ddl))
        except Exception:
            logger.exception("索引迁移跳过: {}", ddl)


async def _migrate_door_policy(session) -> None:
    """把旧全站 button_open / face_auto 落到各店门策略（仅工厂默认店）。"""
    from app.models import SiteSettings, Store
    from app.services import door_policy as door_pol
    from app.services import site_settings as settings_svc

    cfg = await settings_svc.get_or_create(session)
    rows = list((await session.exec(select(Store))).all())
    dirty = False
    for store in rows:
        if door_pol.migrate_store_from_site(store, cfg):
            session.add(store)
            dirty = True
            logger.info("迁移: store {} 门策略自全站开关", store.id)
    if dirty:
        await session.commit()
    # 旧字段保留只读兼容，不再作为运行时权威


async def init_db() -> None:
    # 确保新表注册进 metadata
    import app.models  # noqa: F401
    from app.services import stores as stores_svc

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
        await _migrate_sqlite(conn)
    factory = session_factory()
    async with factory() as session:
        result = await session.exec(select(Room).where(Room.enabled == True))  # noqa: E712
        room = result.first()
        if room is None:
            session.add(
                Room(
                    name=settings.default_room_name,
                    enabled=True,
                    gate_connected=False,
                    gate_status="disconnected",
                )
            )
            await session.commit()
        await stores_svc.ensure_default_store(session)
        await _migrate_door_policy(session)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    factory = session_factory()
    async with factory() as session:
        yield session
