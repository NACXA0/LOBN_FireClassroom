from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import (
    AdminEvent,
    Booking,
    Coupon,
    DoorOpenRequest,
    LedgerAccount,
    LedgerEntry,
    Room,
    User,
    UserCoupon,
    Voucher,
)
from app.schemas import (
    BookingOut,
    CouponCreateBody,
    GrantMinutesBody,
    RoomUpdateBody,
    SiteSettingsOut,
    SiteSettingsUpdateBody,
    StaffLoginBody,
    StaffTokenOut,
    VoucherCreateBody,
)
from app.security.staff_auth import create_staff_token, current_staff, verify_staff_password
from app.services import ledger, site_settings
from app.services.booking import cancel_booking_staff, confirm_booking_staff
from app.services.classroom import apply_door_status, room_public_dict
from app.services.maintenance import run_maintenance_once


async def _log(session: AsyncSession, actor: str, action: str, detail: str = "", ref_type: str = "", ref_id: str = "") -> None:
    session.add(AdminEvent(actor=actor, action=action, detail=detail, ref_type=ref_type, ref_id=ref_id))
    await session.commit()

router = APIRouter(prefix="/api/admin", tags=["管理-店员"])

_BOOKING_SORT = {
    "id": Booking.id,
    "start_ts": Booking.start_ts,
    "end_ts": Booking.end_ts,
    "created_at": Booking.created_at,
    "minutes": Booking.minutes,
    "status": Booking.status,
    "user_id": Booking.user_id,
}
_USER_SORT = {
    "id": User.id,
    "created_at": User.created_at,
    "nickname": User.nickname,
    "face_status": User.face_status,
}
_VOUCHER_SORT = {
    "id": Voucher.id,
    "created_at": Voucher.created_at,
    "code": Voucher.code,
    "status": Voucher.status,
    "minutes": Voucher.minutes,
}
_COUPON_SORT = {
    "id": Coupon.id,
    "code": Coupon.code,
    "gift_minutes": Coupon.gift_minutes,
}


def _page_args(page: int, page_size: int) -> tuple[int, int]:
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    return page, page_size


def _order(col_expr, order: str):
    return col_expr.asc() if order.lower() == "asc" else col_expr.desc()


@router.post("/login", response_model=StaffTokenOut)
async def login(body: StaffLoginBody):
    from app.config import settings

    if body.username != settings.staff_username or not verify_staff_password(body.password):
        raise HTTPException(401, "用户名或口令错误")
    return StaffTokenOut(access_token=create_staff_token(body.username))


@router.get("/me")
async def me(username: str = Depends(current_staff)):
    return {"username": username, "role": "staff"}


@router.get("/rooms")
async def list_rooms(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    result = await session.exec(select(Room).order_by(Room.id))
    return {"items": [room_public_dict(r) for r in result.all()]}


@router.patch("/rooms/{room_id}")
async def update_room(
    room_id: int,
    body: RoomUpdateBody,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    room = await session.get(Room, room_id)
    if room is None:
        raise HTTPException(404, "教室不存在")
    if body.name is not None:
        room.name = body.name
    if body.enabled is not None:
        room.enabled = body.enabled
    await apply_door_status(
        session,
        room,
        gate_status=body.gate_status,
        gate_connected=body.gate_connected,
        inner_status=body.inner_status,
    )
    await session.commit()
    await session.refresh(room)
    return room_public_dict(room)


@router.get("/bookings")
async def list_bookings(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
    q: str = "",
    status: str | None = None,
    sort: str = "start_ts",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    page, page_size = _page_args(page, page_size)
    filters = []
    if status:
        filters.append(Booking.status == status)
    if q.strip():
        like = f"%{q.strip()}%"
        from sqlalchemy import String, cast

        filters.append(
            or_(
                Booking.order_id.like(like),  # type: ignore[attr-defined]
                cast(Booking.user_id, String).like(like),
            )
        )

    from sqlalchemy import and_ as _and

    where_clause = _and(*filters) if filters else True
    sort_col = _BOOKING_SORT.get(sort, Booking.start_ts)
    total = (
        await session.exec(select(func.count()).select_from(Booking).where(where_clause))
    ).one()
    result = await session.exec(
        select(Booking)
        .where(where_clause)
        .order_by(_order(sort_col, order))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        {
            "id": b.id,
            "user_id": b.user_id,
            "room_id": b.room_id,
            "start_ts": b.start_ts,
            "end_ts": b.end_ts,
            "status": b.status,
            "order_id": b.order_id,
            "minutes": b.minutes,
            "created_at": b.created_at,
        }
        for b in result.all()
    ]
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.post("/bookings/{booking_id}/cancel", response_model=BookingOut)
async def cancel_booking(
    booking_id: int,
    session: AsyncSession = Depends(get_session),
    username: str = Depends(current_staff),
):
    b = await cancel_booking_staff(session, booking_id)
    await _log(session, username, "booking_cancel", ref_type="booking", ref_id=str(booking_id))
    return BookingOut(
        id=b.id or 0,
        room_id=b.room_id,
        start_ts=b.start_ts,
        end_ts=b.end_ts,
        status=b.status,
        order_id=b.order_id,
        minutes=b.minutes,
    )


@router.post("/bookings/{booking_id}/confirm", response_model=BookingOut)
async def confirm_booking(
    booking_id: int,
    session: AsyncSession = Depends(get_session),
    username: str = Depends(current_staff),
):
    b = await confirm_booking_staff(session, booking_id)
    await _log(session, username, "booking_confirm", ref_type="booking", ref_id=str(booking_id))
    return BookingOut(
        id=b.id or 0,
        room_id=b.room_id,
        start_ts=b.start_ts,
        end_ts=b.end_ts,
        status=b.status,
        order_id=b.order_id,
        minutes=b.minutes,
    )


@router.get("/users")
async def list_users(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
    q: str = "",
    face_status: str | None = None,
    sort: str = "id",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    page, page_size = _page_args(page, page_size)
    from sqlalchemy import and_ as _and
    from sqlalchemy import cast, String

    filters = []
    if face_status:
        filters.append(User.face_status == face_status)
    if q.strip():
        like = f"%{q.strip()}%"
        filters.append(
            or_(
                User.nickname.like(like),  # type: ignore[attr-defined]
                User.phone.like(like),  # type: ignore[attr-defined]
                cast(User.id, String).like(like),
            )
        )
    where_clause = _and(*filters) if filters else True
    sort_col = _USER_SORT.get(sort, User.id)
    total = (await session.exec(select(func.count()).select_from(User).where(where_clause))).one()
    result = await session.exec(
        select(User, LedgerAccount)
        .outerjoin(LedgerAccount, LedgerAccount.user_id == User.id)
        .where(where_clause)
        .order_by(_order(sort_col, order))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for u, acc in result.all():
        items.append(
            {
                "id": u.id,
                "nickname": u.nickname,
                "phone": u.phone,
                "face_status": u.face_status,
                "balance_minutes": acc.balance_minutes if acc else 0,
                "frozen_minutes": acc.frozen_minutes if acc else 0,
                "created_at": u.created_at,
            }
        )
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.post("/ledger/grant")
async def grant_minutes(
    body: GrantMinutesBody,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    user = await session.get(User, body.user_id)
    if user is None:
        raise HTTPException(404, "学员不存在")
    acc = await ledger.grant_minutes(session, body.user_id, body.minutes, body.idempotency_key, body.note)
    await session.commit()
    return {
        "ok": True,
        "user_id": body.user_id,
        "balance_minutes": acc.balance_minutes,
        "frozen_minutes": acc.frozen_minutes,
    }


@router.get("/coupons")
async def list_coupons(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
    q: str = "",
    enabled: bool | None = None,
    sort: str = "id",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    page, page_size = _page_args(page, page_size)
    from sqlalchemy import and_ as _and

    filters = []
    if enabled is not None:
        filters.append(Coupon.enabled == enabled)
    if q.strip():
        like = f"%{q.strip()}%"
        filters.append(or_(Coupon.code.like(like), Coupon.title.like(like)))  # type: ignore[attr-defined]
    where_clause = _and(*filters) if filters else True
    sort_col = _COUPON_SORT.get(sort, Coupon.id)
    total = (await session.exec(select(func.count()).select_from(Coupon).where(where_clause))).one()
    result = await session.exec(
        select(Coupon)
        .where(where_clause)
        .order_by(_order(sort_col, order))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        {
            "id": c.id,
            "code": c.code,
            "title": c.title,
            "gift_minutes": c.gift_minutes,
            "enabled": c.enabled,
        }
        for c in result.all()
    ]
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.post("/coupons")
async def create_coupon(
    body: CouponCreateBody,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    existing = await session.exec(select(Coupon).where(Coupon.code == body.code))
    if existing.first():
        raise HTTPException(409, "优惠券码已存在")
    row = Coupon(code=body.code, title=body.title, gift_minutes=body.gift_minutes, enabled=body.enabled)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return {"id": row.id, "code": row.code, "title": row.title, "gift_minutes": row.gift_minutes, "enabled": row.enabled}


@router.patch("/coupons/{coupon_id}")
async def patch_coupon(
    coupon_id: int,
    body: CouponCreateBody,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    row = await session.get(Coupon, coupon_id)
    if row is None:
        raise HTTPException(404, "优惠券不存在")
    row.code = body.code
    row.title = body.title
    row.gift_minutes = body.gift_minutes
    row.enabled = body.enabled
    await session.commit()
    return {"id": row.id, "code": row.code, "title": row.title, "gift_minutes": row.gift_minutes, "enabled": row.enabled}


@router.get("/vouchers")
async def list_vouchers(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
    q: str = "",
    status: str | None = None,
    sort: str = "id",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    page, page_size = _page_args(page, page_size)
    from sqlalchemy import and_ as _and

    filters = []
    if status:
        filters.append(Voucher.status == status)
    if q.strip():
        like = f"%{q.strip()}%"
        filters.append(Voucher.code.like(like))  # type: ignore[attr-defined]
    where_clause = _and(*filters) if filters else True
    sort_col = _VOUCHER_SORT.get(sort, Voucher.id)
    total = (await session.exec(select(func.count()).select_from(Voucher).where(where_clause))).one()
    result = await session.exec(
        select(Voucher)
        .where(where_clause)
        .order_by(_order(sort_col, order))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        {
            "id": v.id,
            "code": v.code,
            "platform": v.platform,
            "status": v.status,
            "minutes": v.minutes,
            "session": v.session,
            "bound_user_id": v.bound_user_id,
            "created_at": v.created_at,
        }
        for v in result.all()
    ]
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.post("/vouchers")
async def create_voucher(
    body: VoucherCreateBody,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    if body.platform != "self":
        raise HTTPException(400, "管理后台仅可创建自建券")
    existing = await session.exec(select(Voucher).where(Voucher.code == body.code))
    if existing.first():
        raise HTTPException(409, "券码已存在")
    row = Voucher(code=body.code, platform="self", minutes=body.minutes, session=body.session)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return {
        "id": row.id,
        "code": row.code,
        "platform": row.platform,
        "status": row.status,
        "minutes": row.minutes,
        "session": row.session,
    }


@router.get("/stats")
async def stats(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    now = time.time()
    day = 86400
    booking_series = []
    grant_series = []
    deduct_series = []
    redeem_series = []
    for i in range(6, -1, -1):
        start = now - (i + 1) * day
        end = now - i * day
        label_ts = end
        bcount = (
            await session.exec(
                select(func.count()).select_from(Booking).where(Booking.created_at >= start, Booking.created_at < end)
            )
        ).one()
        booking_series.append({"ts": label_ts, "count": int(bcount or 0)})

        granted = (
            await session.exec(
                select(func.coalesce(func.sum(LedgerEntry.delta), 0)).where(
                    LedgerEntry.kind == "staff_grant",
                    LedgerEntry.created_at >= start,
                    LedgerEntry.created_at < end,
                )
            )
        ).one()
        grant_series.append({"ts": label_ts, "minutes": int(granted or 0)})

        deducted = (
            await session.exec(
                select(func.coalesce(func.sum(LedgerEntry.delta), 0)).where(
                    LedgerEntry.kind == "deduct",
                    LedgerEntry.created_at >= start,
                    LedgerEntry.created_at < end,
                )
            )
        ).one()
        deduct_series.append({"ts": label_ts, "minutes": abs(int(deducted or 0))})

        v_red = (
            await session.exec(
                select(func.count())
                .select_from(LedgerEntry)
                .where(
                    LedgerEntry.created_at >= start,
                    LedgerEntry.created_at < end,
                    LedgerEntry.idempotency_key.like("voucher:%"),  # type: ignore[attr-defined]
                )
            )
        ).one()
        c_red = (
            await session.exec(
                select(func.count())
                .select_from(UserCoupon)
                .where(
                    UserCoupon.status == "used",
                    UserCoupon.created_at >= start,
                    UserCoupon.created_at < end,
                )
            )
        ).one()
        redeem_series.append({"ts": label_ts, "count": int(v_red or 0) + int(c_red or 0)})

    users = (await session.exec(select(func.count()).select_from(User))).one()
    active_bookings = (
        await session.exec(
            select(func.count()).select_from(Booking).where(col(Booking.status).in_(["booked", "active"]))
        )
    ).one()
    return {
        "users": int(users or 0),
        "active_bookings": int(active_bookings or 0),
        "bookings_7d": booking_series,
        "staff_grant_minutes_7d": grant_series,
        "deduct_minutes_7d": deduct_series,
        "redeems_7d": redeem_series,
    }


@router.get("/settings", response_model=SiteSettingsOut)
async def get_settings(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    row = await site_settings.get_or_create(session)
    return SiteSettingsOut(**site_settings.public_dict(row))


@router.patch("/settings", response_model=SiteSettingsOut)
async def patch_settings(
    body: SiteSettingsUpdateBody,
    session: AsyncSession = Depends(get_session),
    username: str = Depends(current_staff),
):
    row = await site_settings.get_or_create(session)
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = time.time()
    session.add(row)
    await session.commit()
    await session.refresh(row)
    await _log(session, username, "settings_update", detail=",".join(data.keys()))
    return SiteSettingsOut(**site_settings.public_dict(row))


@router.get("/orders")
async def list_orders(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
    q: str = "",
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """订单=预约单（含分钟与状态），供营业核对。"""
    page, page_size = _page_args(page, page_size)
    filters = []
    if status:
        filters.append(Booking.status == status)
    if q.strip():
        like = f"%{q.strip()}%"
        from sqlalchemy import String, cast

        filters.append(
            or_(
                Booking.order_id.like(like),  # type: ignore[attr-defined]
                cast(Booking.user_id, String).like(like),
            )
        )
    from sqlalchemy import and_ as _and

    where_clause = _and(*filters) if filters else True
    total = (await session.exec(select(func.count()).select_from(Booking).where(where_clause))).one()
    result = await session.exec(
        select(Booking)
        .where(where_clause)
        .order_by(Booking.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        {
            "id": b.id,
            "order_id": b.order_id,
            "user_id": b.user_id,
            "room_id": b.room_id,
            "start_ts": b.start_ts,
            "end_ts": b.end_ts,
            "minutes": b.minutes,
            "status": b.status,
            "created_at": b.created_at,
        }
        for b in result.all()
    ]
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/business")
async def business_summary(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    """营业摘要：今日/本周预约与消耗分钟；附发票抬头配置。"""
    cfg = await site_settings.get_or_create(session)
    now = time.time()
    day0 = now - (now % 86400)  # 粗略 UTC 日界；展示用
    week0 = now - 7 * 86400

    async def _cnt(since: float, statuses: list[str]) -> int:
        return int(
            (
                await session.exec(
                    select(func.count())
                    .select_from(Booking)
                    .where(Booking.created_at >= since, col(Booking.status).in_(statuses))
                )
            ).one()
            or 0
        )

    async def _mins(since: float, kind: str) -> int:
        return abs(
            int(
                (
                    await session.exec(
                        select(func.coalesce(func.sum(LedgerEntry.delta), 0)).where(
                            LedgerEntry.kind == kind,
                            LedgerEntry.created_at >= since,
                        )
                    )
                ).one()
                or 0
            )
        )

    return {
        "today_bookings": await _cnt(day0, ["booked", "active", "done", "pending_confirm"]),
        "week_bookings": await _cnt(week0, ["booked", "active", "done", "pending_confirm"]),
        "week_deduct_minutes": await _mins(week0, "deduct"),
        "week_grant_minutes": await _mins(week0, "staff_grant"),
        "pending_confirm": await _cnt(0, ["pending_confirm"]),
        "invoice_title": cfg.invoice_title,
        "invoice_tax_no": cfg.invoice_tax_no,
        "display_name": cfg.display_name,
    }


@router.get("/events")
async def list_events(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
):
    page, page_size = _page_args(page, page_size)
    total = (await session.exec(select(func.count()).select_from(AdminEvent))).one()
    result = await session.exec(
        select(AdminEvent).order_by(AdminEvent.ts.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    items = [
        {
            "id": e.id,
            "ts": e.ts,
            "actor": e.actor,
            "action": e.action,
            "detail": e.detail,
            "ref_type": e.ref_type,
            "ref_id": e.ref_id,
        }
        for e in result.all()
    ]
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/door-requests")
async def list_door_requests(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
):
    page, page_size = _page_args(page, page_size)
    total = (await session.exec(select(func.count()).select_from(DoorOpenRequest))).one()
    result = await session.exec(
        select(DoorOpenRequest)
        .order_by(DoorOpenRequest.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        {
            "id": r.id,
            "grant_id": r.grant_id,
            "user_id": r.user_id,
            "room_id": r.room_id,
            "status": r.status,
            "created_at": r.created_at,
            "consumed_at": r.consumed_at,
        }
        for r in result.all()
    ]
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/ops/health")
async def ops_health(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_staff),
):
    from app.config import settings
    from pathlib import Path

    db_path = settings.data_path() / "classroom.sqlite3"
    staging = settings.data_path() / "face_staging"
    staging_count = len(list(staging.glob("*"))) if staging.exists() else 0
    return {
        "ok": True,
        "app_env": settings.app_env,
        "db_exists": db_path.exists(),
        "db_bytes": db_path.stat().st_size if db_path.exists() else 0,
        "face_staging_files": staging_count,
        "timezone": settings.timezone,
    }


@router.post("/ops/maintenance")
async def ops_maintenance(_: str = Depends(current_staff)):
    await run_maintenance_once()
    return {"ok": True, "message": "已执行清理（人脸暂存 / 过期令牌 / 孤儿文件）"}


@router.post("/ops/backup")
async def ops_backup(_: str = Depends(current_staff)):
    """手动备份 SQLite（sqlite .backup 语义的文件拷贝）。"""
    import shutil
    from datetime import datetime, timezone
    from pathlib import Path

    from app.config import settings

    src = settings.data_path() / "classroom.sqlite3"
    if not src.exists():
        raise HTTPException(404, "数据库不存在")
    backup_dir = settings.data_path() / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = backup_dir / f"classroom-{stamp}.sqlite3"
    shutil.copy2(src, dest)
    # 顺带拷贝 WAL 若存在
    for suffix in ("-wal", "-shm"):
        side = Path(str(src) + suffix)
        if side.exists():
            shutil.copy2(side, Path(str(dest) + suffix))
    return {"ok": True, "path": str(dest), "bytes": dest.stat().st_size}
