from __future__ import annotations

import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import (
    AdminEvent,
    Booking,
    CenterHeartbeat,
    Coupon,
    DoorOpenRequest,
    Grant,
    InvoiceRequest,
    LedgerAccount,
    LedgerEntry,
    Product,
    Room,
    StaffStoreRole,
    Teacher,
    TeacherPresence,
    TeacherShift,
    User,
    UserCoupon,
    Voucher,
)
from app.schemas import (
    AlertAckBody,
    BookingOut,
    CouponCreateBody,
    DateOverrideBody,
    EntitlementGrantBody,
    GrantMinutesBody,
    InvoicePatchBody,
    RoomUpdateBody,
    SiteSettingsOut,
    SiteSettingsUpdateBody,
    StaffLoginBody,
    StaffRoleUpsertBody,
    StaffTokenOut,
    StaffWxLoginBody,
    TeacherCreateBody,
    TeacherPresenceBody,
    TeacherShiftCreateBody,
    TeacherUpdateBody,
    ProductCreateBody,
    ProductUpdateBody,
    StoreCreateBody,
    StoreUpdateBody,
    VoucherCreateBody,
)
from app.services import alerts as alert_svc
from app.security.staff_auth import (
    StaffPrincipal,
    current_staff,
    legacy_admin_principal,
    token_for_principal,
    verify_staff_password,
)
from app.services import date_overrides, ledger, learn as learn_svc, site_settings, shop as shop_svc, stores as stores_svc, teachers as teachers_svc
from app.services import staff_accounts as staff_svc
from app.services import marketing as marketing_svc
from app.services.booking import cancel_booking_staff, confirm_booking_staff
from app.services.classroom import apply_door_status, room_public_dict
from app.services.maintenance import run_maintenance_once
from app.services.site_settings import (
    shanghai_day_bounds,
    shanghai_week_bounds,
    weekday_open,
)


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


@router.get("/auth-mode")
async def auth_mode():
    """公开：前端据此决定是否跳过登录页。"""
    from app.config import settings

    return {
        "is_prod": bool(settings.is_prod),
        "staff_username": settings.staff_username,
        "wx_login": bool(settings.admin_phones) or bool(settings.is_prod),
        "password_login": (not settings.is_prod) or (not settings.admin_phones),
    }


@router.post("/login", response_model=StaffTokenOut)
async def login(body: StaffLoginBody):
    from app.config import settings

    if settings.is_prod and settings.admin_phones:
        raise HTTPException(400, "生产环境请使用微信扫码登录")
    if not settings.is_prod:
        return StaffTokenOut(access_token=token_for_principal(legacy_admin_principal()))
    if body.username != settings.staff_username or not verify_staff_password(body.password):
        raise HTTPException(401, "用户名或口令错误")
    return StaffTokenOut(access_token=token_for_principal(legacy_admin_principal()))


@router.post("/wx-login")
async def wx_login(
    body: StaffWxLoginBody,
    session: AsyncSession = Depends(get_session),
):
    """小程序/扫码：wx.login code；未绑定时才需要 phone_code（getPhoneNumber）。"""
    from app.services.wechat import code2session, get_phone_number

    try:
        wx = await code2session(body.code)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    openid = str(wx.get("openid") or "")
    phone = None
    if body.phone_code:
        try:
            phone = await get_phone_number(body.phone_code)
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc
    token, meta = await staff_svc.bind_openid_and_login(session, openid=openid, phone=phone)
    if meta.get("need_phone"):
        return {"need_phone": True, "message": "请授权手机号完成绑定"}
    if body.ticket_id:
        await staff_svc.complete_login_ticket(session, body.ticket_id, token, meta.get("actor") or "")
    await _log(session, meta.get("actor") or openid, "staff_wx_login", detail=meta.get("phone") or "")
    return {
        "access_token": token,
        "token_type": "bearer",
        "need_phone": False,
        **{k: v for k, v in meta.items() if k != "need_phone"},
    }


@router.post("/login-ticket")
async def create_login_ticket(session: AsyncSession = Depends(get_session)):
    ticket = await staff_svc.create_login_ticket(session)
    return {"ticket_id": ticket.id, "expires_at": ticket.expires_at}


@router.get("/login-ticket/{ticket_id}")
async def poll_login_ticket(ticket_id: str, session: AsyncSession = Depends(get_session)):
    return await staff_svc.poll_login_ticket(session, ticket_id)


@router.get("/me")
async def me(staff: StaffPrincipal = Depends(current_staff)):
    from app.config import settings

    staff_role = "admin" if staff.is_admin else staff.kind
    return {
        "username": staff.phone or staff.openid or settings.staff_username,
        "actor": staff.actor,
        "role": "staff",
        "staff_role": staff_role,
        "is_admin": staff.is_admin,
        "legacy": staff.legacy,
        "phone": staff.phone,
        "store_ids": staff.store_ids,
        "store_roles": staff.store_roles,
        "active_store_id": staff.active_store_id,
        "is_prod": bool(settings.is_prod),
        "can_edit_price": staff.can_edit_price(staff.active_store_id),
        "can_manage_stores": staff.legacy or staff.is_admin,
        "can_manage_staff": staff.legacy or staff.is_admin,
        "can_ops": staff.legacy or staff.is_admin,
    }


@router.get("/staff-accounts")
async def admin_list_staff(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    staff.require_admin()
    return {"items": await staff_svc.list_accounts(session)}


@router.post("/staff-accounts")
async def admin_upsert_staff_role(
    body: StaffRoleUpsertBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    staff.require_admin()
    row = await staff_svc.upsert_account_with_role(
        session, phone=body.phone, store_id=body.store_id, role=body.role
    )
    await _log(
        session,
        staff.actor,
        "staff_role_upsert",
        detail=f"{body.phone}:{body.role}:store={body.store_id}",
        ref_type="staff",
        ref_id=str(row.id),
    )
    roles = list(
        (await session.exec(select(StaffStoreRole).where(StaffStoreRole.account_id == row.id))).all()
    )
    return staff_svc.account_public(row, roles)


@router.delete("/staff-accounts/{account_id}")
async def admin_delete_staff(
    account_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    staff.require_admin()
    await staff_svc.delete_account(session, account_id)
    await _log(session, staff.actor, "staff_account_delete", ref_type="staff", ref_id=str(account_id))
    return {"ok": True}


@router.delete("/staff-roles/{role_id}")
async def admin_delete_staff_role(
    role_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    staff.require_admin()
    await staff_svc.delete_store_role(session, role_id)
    await _log(session, staff.actor, "staff_role_delete", ref_type="staff_role", ref_id=str(role_id))
    return {"ok": True}


@router.get("/rooms")
async def list_rooms(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
):
    result = await session.exec(select(Room).order_by(Room.id))
    return {"items": [room_public_dict(r) for r in result.all()]}


@router.patch("/rooms/{room_id}")
async def update_room(
    room_id: int,
    body: RoomUpdateBody,
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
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
    _: StaffPrincipal = Depends(current_staff),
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
    staff: StaffPrincipal = Depends(current_staff),
):
    b = await cancel_booking_staff(session, booking_id)
    await _log(session, staff.actor, "booking_cancel", ref_type="booking", ref_id=str(booking_id))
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
    staff: StaffPrincipal = Depends(current_staff),
):
    b = await confirm_booking_staff(session, booking_id)
    await _log(session, staff.actor, "booking_confirm", ref_type="booking", ref_id=str(booking_id))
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
    _: StaffPrincipal = Depends(current_staff),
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
    _: StaffPrincipal = Depends(current_staff),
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
    _: StaffPrincipal = Depends(current_staff),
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
    _: StaffPrincipal = Depends(current_staff),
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
    _: StaffPrincipal = Depends(current_staff),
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
    _: StaffPrincipal = Depends(current_staff),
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
            "product_id": v.product_id,
            "grant_kind": v.grant_kind,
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
    _: StaffPrincipal = Depends(current_staff),
):
    if body.platform != "self":
        raise HTTPException(400, "管理后台仅可创建自建券")
    existing = await session.exec(select(Voucher).where(Voucher.code == body.code))
    if existing.first():
        raise HTTPException(409, "券码已存在")
    grant_kind = body.grant_kind if body.grant_kind in ("product", "trial_once") else "product"
    if grant_kind == "product" and body.product_id:
        product = await session.get(Product, body.product_id)
        if product is None:
            raise HTTPException(400, "商品不存在")
    row = Voucher(
        code=body.code,
        platform="self",
        minutes=body.minutes,
        session=body.session,
        product_id=body.product_id,
        grant_kind=grant_kind,
    )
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
        "product_id": row.product_id,
        "grant_kind": row.grant_kind,
    }


@router.post("/vouchers/{voucher_id}/void")
async def void_voucher(
    voucher_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await marketing_svc.void_voucher(session, voucher_id)
    await _log(session, staff.actor, "voucher_void", ref_type="voucher", ref_id=str(voucher_id))
    return {"id": row.id, "status": row.status}


@router.get("/stores")
async def admin_list_stores(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    await stores_svc.ensure_default_store(session)
    items = await stores_svc.list_stores(session, enabled_only=False)
    allowed = staff.filter_store_ids()
    if allowed is not None:
        items = [s for s in items if s.id in allowed]
    return {"items": [stores_svc.store_admin_dict(s) for s in items]}


@router.post("/stores")
async def admin_create_store(
    body: StoreCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    staff.require_admin()
    row = await stores_svc.create_store(session, body.model_dump())
    await _log(session, staff.actor, "store_create", ref_type="store", ref_id=str(row.id))
    return stores_svc.store_admin_dict(row)


@router.patch("/stores/{store_id}")
async def admin_patch_store(
    store_id: int,
    body: StoreUpdateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    staff.require_admin()
    row = await stores_svc.update_store(session, store_id, body.model_dump(exclude_unset=True))
    await _log(session, staff.actor, "store_update", ref_type="store", ref_id=str(store_id))
    return stores_svc.store_admin_dict(row)


@router.get("/products")
async def admin_list_products(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
):
    stores = await stores_svc.list_stores(session, enabled_only=True)
    items = await shop_svc.list_products(session, enabled_only=False)
    return {
        "items": [shop_svc.product_public(p, store_count=len(stores)) for p in items],
        "store_count": len(stores),
    }


@router.post("/products")
async def admin_create_product(
    body: ProductCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    # 新建商品含定价：仅店长（或 legacy）
    sid = staff.active_store_id or (staff.store_ids[0] if staff.store_ids else 1)
    staff.require_price_edit(sid)
    row = await shop_svc.create_product(session, **body.model_dump())
    await _log(session, staff.actor, "product_create", ref_type="product", ref_id=str(row.id))
    return shop_svc.product_public(row)


@router.patch("/products/{product_id}")
async def admin_patch_product(
    product_id: int,
    body: ProductUpdateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    data = body.model_dump(exclude_unset=True)
    sid = staff.active_store_id or (staff.store_ids[0] if staff.store_ids else 1)
    # 商品新建/改价/改结构：仅店长（运维不可；平台管理员也不做单店定价）
    staff.require_price_edit(sid)
    row = await shop_svc.update_product(session, product_id, data)
    await _log(session, staff.actor, "product_update", ref_type="product", ref_id=str(product_id))
    return shop_svc.product_public(row)


@router.post("/product-orders/{order_id}/void")
async def admin_void_product_order(
    order_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await shop_svc.void_unused_order(session, order_id)
    await _log(session, staff.actor, "product_order_void", ref_type="product_order", ref_id=str(order_id))
    return {"id": row.id, "status": row.status}


@router.post("/uploads")
async def admin_upload(
    file: UploadFile = File(...),
    _: StaffPrincipal = Depends(current_staff),
):
    """店员上传：客服码、指引图、课件等。返回可公开访问的 /uploads/... URL。"""
    raw_name = (file.filename or "file").replace("\\", "/").split("/")[-1]
    ext = Path(raw_name).suffix.lower()
    if ext not in {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".pdf",
        ".doc",
        ".docx",
        ".ppt",
        ".pptx",
        ".xls",
        ".xlsx",
    }:
        raise HTTPException(400, "不支持的文件类型")
    data = await file.read()
    if len(data) > 40 * 1024 * 1024:
        raise HTTPException(400, "文件过大")
    folder = settings.data_path() / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    path = folder / name
    path.write_bytes(data)
    url = f"/uploads/{name}"
    return {"url": url, "name": raw_name, "size": len(data)}


@router.get("/users/{user_id}/entitlements")
async def admin_user_entitlements(
    user_id: int,
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
):
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "学员不存在")
    summary = await shop_svc.user_entitlement_summary(session, user_id)
    items = await shop_svc.list_user_entitlements(session, user_id)
    return {"user_id": user_id, **summary, "items": items}


@router.post("/entitlements/grant")
async def admin_grant_entitlement(
    body: EntitlementGrantBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    user = await session.get(User, body.user_id)
    if user is None:
        raise HTTPException(404, "学员不存在")
    result = await shop_svc.admin_grant(
        session, user_id=body.user_id, product_id=body.product_id, note=body.note
    )
    await _log(
        session,
        staff.actor,
        "entitlement_grant",
        detail=f"user={body.user_id} product={body.product_id} note={body.note}",
        ref_type="entitlement",
        ref_id=str(result.get("entitlement_id") or ""),
    )
    return result


@router.post("/entitlements/{entitlement_id}/revoke")
async def admin_revoke_entitlement(
    entitlement_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    ent = await shop_svc.admin_revoke(session, entitlement_id)
    await _log(
        session,
        staff.actor,
        "entitlement_revoke",
        detail=f"user={ent.user_id} kind={ent.kind}",
        ref_type="entitlement",
        ref_id=str(entitlement_id),
    )
    return {"id": ent.id, "status": ent.status}


class _CourseBody(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    cover_url: str = ""
    sort_order: int = 0
    enabled: bool = True


class _MaterialBody(BaseModel):
    course_id: int
    title: str = Field(min_length=1, max_length=128)
    kind: str
    file_url: str = ""
    image_urls: list[str] = Field(default_factory=list)
    require_pack: bool = False
    sort_order: int = 0
    enabled: bool = True


class _QuizBody(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    course_id: int | None = None
    require_pack: bool = False
    sort_order: int = 0
    enabled: bool = True


class _ImportBody(BaseModel):
    text: str = Field(min_length=1)
    fmt: str = "csv"


@router.get("/courses")
async def admin_courses(session: AsyncSession = Depends(get_session), _: StaffPrincipal = Depends(current_staff)):
    items = await learn_svc.list_courses(session, enabled_only=False)
    return {"items": [learn_svc.course_public(c) for c in items]}


@router.post("/courses")
async def admin_create_course(
    body: _CourseBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await learn_svc.admin_create_course(session, **body.model_dump())
    await _log(session, staff.actor, "course_create", ref_type="course", ref_id=str(row.id))
    return learn_svc.course_public(row)


@router.patch("/courses/{course_id}")
async def admin_patch_course(
    course_id: int,
    body: _CourseBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await learn_svc.admin_update_course(session, course_id, body.model_dump(exclude_unset=True))
    await _log(session, staff.actor, "course_update", ref_type="course", ref_id=str(course_id))
    return learn_svc.course_public(row)


@router.get("/courses/{course_id}/materials")
async def admin_course_materials(
    course_id: int,
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
):
    mats = await learn_svc.admin_list_materials(session, course_id)
    return {"items": [learn_svc.material_public(m, locked=False) for m in mats]}


@router.post("/materials")
async def admin_create_material(
    body: _MaterialBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await learn_svc.admin_create_material(session, **body.model_dump())
    await _log(session, staff.actor, "material_create", ref_type="material", ref_id=str(row.id))
    return learn_svc.material_public(row, locked=False)


@router.patch("/materials/{material_id}")
async def admin_patch_material(
    material_id: int,
    body: _MaterialBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    data = body.model_dump(exclude_unset=True)
    data.pop("course_id", None)
    row = await learn_svc.admin_update_material(session, material_id, data)
    await _log(session, staff.actor, "material_update", ref_type="material", ref_id=str(material_id))
    return learn_svc.material_public(row, locked=False)


@router.get("/quizzes")
async def admin_quizzes(session: AsyncSession = Depends(get_session), _: StaffPrincipal = Depends(current_staff)):
    items = await learn_svc.admin_list_quizzes(session)
    out = []
    for q in items:
        qs = await learn_svc.admin_list_questions(session, q.id or 0)
        out.append(learn_svc.quiz_public(q, locked=False, question_count=len(qs)))
    return {"items": out}


@router.post("/quizzes")
async def admin_create_quiz(
    body: _QuizBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await learn_svc.admin_create_quiz(session, **body.model_dump())
    await _log(session, staff.actor, "quiz_create", ref_type="quiz", ref_id=str(row.id))
    return learn_svc.quiz_public(row, locked=False)


@router.patch("/quizzes/{quiz_id}")
async def admin_patch_quiz(
    quiz_id: int,
    body: _QuizBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await learn_svc.admin_update_quiz(session, quiz_id, body.model_dump(exclude_unset=True))
    await _log(session, staff.actor, "quiz_update", ref_type="quiz", ref_id=str(quiz_id))
    return learn_svc.quiz_public(row, locked=False)


@router.get("/quizzes/{quiz_id}/questions")
async def admin_quiz_questions(
    quiz_id: int,
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
):
    qs = await learn_svc.admin_list_questions(session, quiz_id)
    return {"items": [learn_svc.question_public(q, with_answer=True) for q in qs]}


@router.post("/quizzes/{quiz_id}/import")
async def admin_import_questions(
    quiz_id: int,
    body: _ImportBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    result = await learn_svc.import_questions(session, quiz_id, text=body.text, fmt=body.fmt)
    await _log(
        session,
        staff.actor,
        "quiz_import",
        detail=f"imported={result.get('imported')}",
        ref_type="quiz",
        ref_id=str(quiz_id),
    )
    return result


@router.get("/stats")
async def stats(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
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
    _: StaffPrincipal = Depends(current_staff),
):
    row = await site_settings.get_or_create(session)
    return SiteSettingsOut(**site_settings.public_dict(row))


@router.patch("/settings", response_model=SiteSettingsOut)
async def patch_settings(
    body: SiteSettingsUpdateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await site_settings.get_or_create(session)
    data = body.model_dump(exclude_unset=True)
    feature_keys = {
        "wifi_ssid",
        "wifi_password",
        "wifi_connect_enabled",
        "service_phones",
        "printer_enabled",
        "rank_enabled",
        "points_enabled",
        "points_per_hour",
        "session_valid_hours",
        "address",
        "address_short",
        "latitude",
        "longitude",
        "service_qr_url",
        "guide_body",
    }
    bump = bool(feature_keys & set(data.keys()))
    for key, value in data.items():
        if key == "service_phones" and value is not None:
            # 过滤空号后回写 JSON
            import json

            phones = site_settings.parse_service_phones(value if isinstance(value, str) else json.dumps(value))
            value = json.dumps(phones, ensure_ascii=False)
        setattr(row, key, value)
    if bump and "features_version" not in data:
        row.features_version = int(row.features_version or 1) + 1
    row.updated_at = time.time()
    session.add(row)
    await session.commit()
    await session.refresh(row)
    await _log(session, staff.actor, "settings_update", detail=",".join(data.keys()))
    return SiteSettingsOut(**site_settings.public_dict(row))


@router.get("/orders")
async def list_orders(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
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
    _: StaffPrincipal = Depends(current_staff),
):
    """营业摘要：Asia/Shanghai 今日/本周 + 利用率。"""
    cfg = await site_settings.get_or_create(session)
    day0, day1 = shanghai_day_bounds()
    week0, _week1 = shanghai_week_bounds()
    statuses = ["booked", "active", "done", "pending_confirm"]

    async def _cnt_created(since: float, until: float | None, st: list[str]) -> int:
        q = select(func.count()).select_from(Booking).where(
            Booking.created_at >= since, col(Booking.status).in_(st)
        )
        if until is not None:
            q = q.where(Booking.created_at < until)
        return int((await session.exec(q)).one() or 0)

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

    # 今日已预约分钟（按开始日落在今日）
    today_rows = (
        await session.exec(
            select(Booking).where(
                col(Booking.status).in_(statuses),
                Booking.start_ts >= day0,
                Booking.start_ts < day1,
            )
        )
    ).all()
    booked_minutes = sum(int(b.minutes or 0) for b in today_rows)

    # 今日开放分钟：停约日 / 覆盖 / 默认星期+时段
    ov = await date_overrides.get_for_day(session, date_overrides.day_str(day0 + 1))
    open_minutes = 0
    utilization_label = ""
    if ov and ov.closed_all_day:
        open_minutes = 0
        utilization_label = "今日不开放"
    elif not weekday_open(cfg, day0 + 3600) and not ov:
        open_minutes = 0
        utilization_label = "今日不开放"
    else:
        if ov and not ov.closed_all_day:
            o_start, o_end = int(ov.open_minute_start), int(ov.open_minute_end)
        else:
            o_start, o_end = int(cfg.open_minute_start), int(cfg.open_minute_end)
        if o_start == 0 and o_end >= 1440:
            open_minutes = 1440
        elif o_start < o_end:
            open_minutes = o_end - o_start
        elif o_start > o_end:
            open_minutes = (1440 - o_start) + o_end
        else:
            open_minutes = 0
            utilization_label = "今日不开放"

    util = None
    if open_minutes > 0:
        util = round(min(1.0, booked_minutes / open_minutes), 4)
        utilization_label = f"{booked_minutes}/{open_minutes} 分钟"
    elif not utilization_label:
        utilization_label = "今日不开放"

    return {
        "today_bookings": await _cnt_created(day0, day1, statuses),
        "week_bookings": await _cnt_created(week0, None, statuses),
        "week_deduct_minutes": await _mins(week0, "deduct"),
        "week_grant_minutes": await _mins(week0, "staff_grant"),
        "pending_confirm": await _cnt_created(0, None, ["pending_confirm"]),
        "today_booked_minutes": booked_minutes,
        "today_open_minutes": open_minutes,
        "utilization": util,
        "utilization_label": utilization_label,
        "invoice_title": cfg.invoice_title,
        "invoice_tax_no": cfg.invoice_tax_no,
        "display_name": cfg.display_name,
        "timezone": "Asia/Shanghai",
        "day0": day0,
        "week0": week0,
    }


@router.get("/occupancy")
async def occupancy(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
):
    """占用看板：有有效授权且未结束=占用中；开始前 lead 内=即将开始；否则空闲。门态单独。"""
    cfg = await site_settings.get_or_create(session)
    room = (await session.exec(select(Room).where(Room.enabled == True))).first()  # noqa: E712
    now = time.time()
    lead = max(0, int(cfg.grant_window_lead_sec))
    grants = (
        await session.exec(
            select(Grant).where(
                col(Grant.status).in_(["pending", "opened"]),
                Grant.window_end >= now,
            )
        )
    ).all()
    state = "idle"
    current = None
    for g in grants:
        if g.window_start <= now <= g.window_end:
            state = "occupied"
            current = g
            break
        if now < g.window_start <= now + lead:
            state = "upcoming"
            current = g
    hb_rows = list((await session.exec(select(CenterHeartbeat))).all())
    hb = max(hb_rows, key=lambda x: float(x.ts or 0)) if hb_rows else None
    center_online = bool(hb and hb.ts and now - hb.ts < 120)
    return {
        "state": state,
        "label": {"idle": "空闲", "occupied": "占用中", "upcoming": "即将开始"}[state],
        "grant_id": current.grant_id if current else None,
        "window_start": current.window_start if current else None,
        "window_end": current.window_end if current else None,
        "inner_status": room.inner_status if room else "unknown",
        "gate_status": room.gate_status if room else "disconnected",
        "center_online": center_online,
        "center_heartbeat_at": hb.ts if hb else 0,
        "hot_persons": hb.hot_persons if hb else 0,
        "door_adapter": hb.door_adapter if hb else "",
        "center_store_id": hb.id if hb else None,
    }


@router.get("/events")
async def list_events(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    action: str | None = None,
):
    page, page_size = _page_args(page, page_size)
    filters = []
    if action:
        filters.append(AdminEvent.action == action)
    from sqlalchemy import and_ as _and

    where_clause = _and(*filters) if filters else True
    total = (await session.exec(select(func.count()).select_from(AdminEvent).where(where_clause))).one()
    result = await session.exec(
        select(AdminEvent)
        .where(where_clause)
        .order_by(AdminEvent.ts.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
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
    _: StaffPrincipal = Depends(current_staff),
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
            "result": r.result or "",
            "command_id": r.command_id or "",
            "passage_people": r.passage_people,
            "passage_strangers": r.passage_strangers,
            "created_at": r.created_at,
            "consumed_at": r.consumed_at,
        }
        for r in result.all()
    ]
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/date-overrides")
async def list_date_overrides(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
):
    today = date_overrides.day_str(time.time())
    rows = await date_overrides.list_upcoming(session, today, limit=120)
    return {"items": [date_overrides.override_public(r) for r in rows]}


@router.post("/date-overrides")
async def upsert_date_override(
    body: DateOverrideBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await date_overrides.upsert(
        session,
        day=body.day,
        closed_all_day=body.closed_all_day,
        open_minute_start=body.open_minute_start,
        open_minute_end=body.open_minute_end,
        note=body.note,
    )
    await _log(session, staff.actor, "date_override", detail=body.day, ref_id=body.day)
    return date_overrides.override_public(row)


@router.delete("/date-overrides/{day}")
async def delete_date_override(
    day: str,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    ok = await date_overrides.delete_day(session, day)
    if not ok:
        raise HTTPException(404, "停约日不存在")
    await _log(session, staff.actor, "date_override_delete", detail=day, ref_id=day)
    return {"ok": True}


@router.get("/invoices")
async def list_invoices(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    page, page_size = _page_args(page, page_size)
    filters = []
    if status:
        filters.append(InvoiceRequest.status == status)
    from sqlalchemy import and_ as _and

    where_clause = _and(*filters) if filters else True
    total = (await session.exec(select(func.count()).select_from(InvoiceRequest).where(where_clause))).one()
    result = await session.exec(
        select(InvoiceRequest)
        .where(where_clause)
        .order_by(InvoiceRequest.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        {
            "id": r.id,
            "order_id": r.order_id,
            "user_id": r.user_id,
            "title": r.title,
            "tax_no": r.tax_no,
            "email": r.email,
            "status": r.status,
            "note": r.note,
            "created_at": r.created_at,
            "updated_at": r.updated_at,
        }
        for r in result.all()
    ]
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.patch("/invoices/{invoice_id}")
async def patch_invoice(
    invoice_id: int,
    body: InvoicePatchBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    if body.status not in ("issued", "rejected"):
        raise HTTPException(400, "status 须为 issued 或 rejected")
    row = await session.get(InvoiceRequest, invoice_id)
    if row is None:
        raise HTTPException(404, "开票申请不存在")
    row.status = body.status
    row.note = body.note
    row.updated_at = time.time()
    await session.commit()
    await _log(session, staff.actor, "invoice_" + body.status, ref_type="invoice", ref_id=str(invoice_id))
    return {"ok": True, "id": row.id, "status": row.status}


@router.get("/ops/health")
async def ops_health(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.config import settings

    staff.require_admin()
    db_path = settings.data_path() / "classroom.sqlite3"
    staging = settings.data_path() / "face_staging"
    staging_count = len(list(staging.glob("*"))) if staging.exists() else 0
    now = time.time()
    hb_rows = await session.exec(select(CenterHeartbeat))
    heartbeats = []
    any_online = False
    latest_ts = 0.0
    for hb in hb_rows.all():
        online = bool(hb.ts and now - hb.ts < 120)
        any_online = any_online or online
        latest_ts = max(latest_ts, float(hb.ts or 0))
        heartbeats.append(
            {
                "store_id": hb.id,
                "online": online,
                "ts": hb.ts,
                "door_adapter": hb.door_adapter,
                "hot_persons": hb.hot_persons,
                "version": hb.version,
            }
        )
    return {
        "ok": True,
        "app_env": settings.app_env,
        "db_exists": db_path.exists(),
        "db_bytes": db_path.stat().st_size if db_path.exists() else 0,
        "face_staging_files": staging_count,
        "timezone": settings.timezone,
        "center_online": any_online,
        "center_heartbeat_at": latest_ts,
        "heartbeats": heartbeats,
        "door_adapter": heartbeats[0]["door_adapter"] if heartbeats else "",
        "hot_persons": heartbeats[0]["hot_persons"] if heartbeats else 0,
    }


@router.get("/ops/backups")
async def ops_backups(staff: StaffPrincipal = Depends(current_staff)):
    staff.require_admin()
    from pathlib import Path

    from app.config import settings

    backup_dir = settings.data_path() / "backups"
    items = []
    if backup_dir.exists():
        for f in sorted(backup_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if f.is_file() and f.suffix in (".sqlite3", ".db", ".zip"):
                items.append(
                    {
                        "name": f.name,
                        "bytes": f.stat().st_size,
                        "mtime": f.stat().st_mtime,
                    }
                )
    return {"items": items[:50]}


@router.post("/ops/maintenance")
async def ops_maintenance(staff: StaffPrincipal = Depends(current_staff)):
    staff.require_admin()
    await run_maintenance_once()
    return {"ok": True, "message": "已执行清理（人脸暂存 / 过期令牌 / 孤儿文件 / 预约状态）"}


@router.post("/ops/backup")
async def ops_backup(staff: StaffPrincipal = Depends(current_staff)):
    """手动备份 SQLite（sqlite .backup 语义的文件拷贝）。"""
    import shutil
    from datetime import datetime, timezone
    from pathlib import Path

    from app.config import settings

    staff.require_admin()
    src = settings.data_path() / "classroom.sqlite3"
    if not src.exists():
        raise HTTPException(404, "数据库不存在")
    backup_dir = settings.data_path() / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = backup_dir / f"classroom-{stamp}.sqlite3"
    shutil.copy2(src, dest)
    for suffix in ("-wal", "-shm"):
        side = Path(str(src) + suffix)
        if side.exists():
            shutil.copy2(side, Path(str(dest) + suffix))
    return {"ok": True, "path": str(dest), "bytes": dest.stat().st_size}


@router.get("/alerts")
async def admin_alerts(
    state: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
    staff: str = Depends(current_staff),
):
    """传感器告警收件箱：只展示，不发继电器。"""
    rows = await alert_svc.list_alerts(session, state=state, limit=limit)
    return {"items": [alert_svc.public_dict(r) for r in rows]}


@router.post("/alerts/{alert_id}/ack")
async def admin_alert_ack(
    alert_id: str,
    body: AlertAckBody,
    session: AsyncSession = Depends(get_session),
    staff: str = Depends(current_staff),
):
    try:
        row = await alert_svc.staff_set_state(
            session,
            alert_id,
            body.state,
            note=body.note,
            reenable_sensor=body.reenable_sensor,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    await _log(session, staff.actor, "alert_ack", detail=body.state, ref_type="alert", ref_id=alert_id)
    return alert_svc.public_dict(row)


def _teacher_admin_dict(t: Teacher, presence: TeacherPresence | None = None) -> dict:
    return {
        **teachers_svc.teacher_public(t),
        "enabled": bool(t.enabled),
        "on_site": bool(presence.on_site) if presence else False,
        "since_ts": presence.since_ts if presence else 0.0,
        "created_at": t.created_at,
    }


@router.get("/teachers")
async def admin_list_teachers(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
):
    rows = (await session.exec(select(Teacher).order_by(Teacher.id))).all()
    presence_map = {
        p.teacher_id: p
        for p in (await session.exec(select(TeacherPresence))).all()
    }
    return {"items": [_teacher_admin_dict(t, presence_map.get(t.id or 0)) for t in rows]}


@router.post("/teachers")
async def admin_create_teacher(
    body: TeacherCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: str = Depends(current_staff),
):
    kind = body.kind if body.kind in ("resident", "guest") else "resident"
    t = Teacher(
        name=body.name.strip(),
        title=body.title.strip(),
        avatar_url=body.avatar_url.strip(),
        kind=kind,
        bio=body.bio.strip(),
        featured=body.featured,
        enabled=body.enabled,
    )
    session.add(t)
    await session.commit()
    await session.refresh(t)
    await _log(session, staff.actor, "teacher_create", detail=t.name, ref_type="teacher", ref_id=str(t.id))
    return _teacher_admin_dict(t)


@router.patch("/teachers/{teacher_id}")
async def admin_patch_teacher(
    teacher_id: int,
    body: TeacherUpdateBody,
    session: AsyncSession = Depends(get_session),
    staff: str = Depends(current_staff),
):
    t = await session.get(Teacher, teacher_id)
    if t is None:
        raise HTTPException(404, "老师不存在")
    data = body.model_dump(exclude_unset=True)
    if "kind" in data and data["kind"] not in ("resident", "guest"):
        raise HTTPException(400, "kind 须为 resident 或 guest")
    for k, v in data.items():
        if isinstance(v, str):
            v = v.strip()
        setattr(t, k, v)
    await session.commit()
    await session.refresh(t)
    presence = await session.get(TeacherPresence, teacher_id)
    await _log(session, staff.actor, "teacher_update", ref_type="teacher", ref_id=str(teacher_id))
    return _teacher_admin_dict(t, presence)


@router.post("/teachers/{teacher_id}/presence")
async def admin_teacher_presence(
    teacher_id: int,
    body: TeacherPresenceBody,
    session: AsyncSession = Depends(get_session),
    staff: str = Depends(current_staff),
):
    row = await teachers_svc.set_presence(session, teacher_id, body.on_site)
    t = await session.get(Teacher, teacher_id)
    await _log(
        session,
        staff,
        "teacher_presence",
        detail="on" if body.on_site else "off",
        ref_type="teacher",
        ref_id=str(teacher_id),
    )
    return _teacher_admin_dict(t, row)  # type: ignore[arg-type]


@router.get("/teacher-shifts")
async def admin_list_shifts(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
    from_ts: float | None = Query(default=None),
    to_ts: float | None = Query(default=None),
):
    now = time.time()
    start = from_ts if from_ts is not None else now - 86400
    end = to_ts if to_ts is not None else now + 14 * 86400
    rows = (
        await session.exec(
            select(TeacherShift)
            .where(TeacherShift.start_ts < end, TeacherShift.end_ts > start)
            .order_by(TeacherShift.start_ts)
        )
    ).all()
    teachers = {
        t.id: t for t in (await session.exec(select(Teacher))).all() if t.id is not None
    }
    items = []
    for s in rows:
        t = teachers.get(s.teacher_id)
        booked = await teachers_svc.count_shift_occupancy(session, s.room_id, s.start_ts, s.end_ts)
        items.append(
            {
                "id": s.id,
                "teacher_id": s.teacher_id,
                "teacher_name": t.name if t else "",
                "kind": t.kind if t else "",
                "room_id": s.room_id,
                "start_ts": s.start_ts,
                "end_ts": s.end_ts,
                "capacity": s.capacity,
                "booked": booked,
                "remaining": max(0, s.capacity - booked),
            }
        )
    return {"items": items}


@router.post("/teacher-shifts")
async def admin_create_shift(
    body: TeacherShiftCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: str = Depends(current_staff),
):
    t = await session.get(Teacher, body.teacher_id)
    if t is None or not t.enabled:
        raise HTTPException(404, "老师不存在")
    if body.end_ts <= body.start_ts:
        raise HTTPException(400, "结束时间必须晚于开始时间")
    cfg = await site_settings.get_or_create(session)
    cap = body.capacity if body.capacity is not None else int(cfg.default_shift_capacity or 12)
    s = TeacherShift(
        teacher_id=body.teacher_id,
        room_id=body.room_id,
        start_ts=body.start_ts,
        end_ts=body.end_ts,
        capacity=max(1, cap),
    )
    session.add(s)
    await session.commit()
    await session.refresh(s)
    await _log(session, staff.actor, "shift_create", ref_type="shift", ref_id=str(s.id))
    return {
        "id": s.id,
        "teacher_id": s.teacher_id,
        "room_id": s.room_id,
        "start_ts": s.start_ts,
        "end_ts": s.end_ts,
        "capacity": s.capacity,
    }


@router.delete("/teacher-shifts/{shift_id}")
async def admin_delete_shift(
    shift_id: int,
    session: AsyncSession = Depends(get_session),
    staff: str = Depends(current_staff),
):
    s = await session.get(TeacherShift, shift_id)
    if s is None:
        raise HTTPException(404, "排班不存在")
    await session.delete(s)
    await session.commit()
    await _log(session, staff.actor, "shift_delete", ref_type="shift", ref_id=str(shift_id))
    return {"ok": True}
