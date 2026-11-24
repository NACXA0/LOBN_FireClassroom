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
    "display_name": "TEXT NOT NULL DEFAULT '消防教室'",
    "welcome_message": "TEXT NOT NULL DEFAULT ''",
    "invoice_title": "TEXT NOT NULL DEFAULT ''",
    "invoice_tax_no": "TEXT NOT NULL DEFAULT ''",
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


async def init_db() -> None:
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


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    factory = session_factory()
    async with factory() as session:
        yield session
