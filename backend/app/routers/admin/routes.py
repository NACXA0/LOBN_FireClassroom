from __future__ import annotations

import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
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
    StaffAccount,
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
    TeacherShiftPatchBody,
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
    normalize_phone,
    register_staff_session,
    token_for_principal,
    verify_staff_password,
)
from app.services import access_control as access_ctl


def store_ops_staff(staff: StaffPrincipal = Depends(current_staff)) -> StaffPrincipal:
    """单店运营：拒绝平台管理员。"""
    staff.require_store_ops()
    return staff


def platform_admin(staff: StaffPrincipal = Depends(current_staff)) -> StaffPrincipal:
    """平台端：门店开通、系统设置、中控大屏等。已切到门店端时拒绝。"""
    staff.require_platform_console()
    return staff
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
    """公开：登录页能力 + 管理端开关/时段（不鉴权）。界面与生产一致，仅微信扫码。"""
    from app.config import settings

    access = access_ctl.access_status_public()
    return {
        "is_prod": bool(settings.is_prod),
        "wx_login": True,
        "password_login": False,
        **access,
    }


@router.post("/dev-login", response_model=StaffTokenOut)
async def dev_login():
    """已废弃：禁止无登录进入。"""
    raise HTTPException(404, "不可用")


@router.post("/login", response_model=StaffTokenOut)
async def login(
    body: StaffLoginBody,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """生产仅微信扫码。非生产：显式示例账号 / 手机号登录（不签发 legacy）。"""
    from app.config import settings
    from app.services.rate_limit import limit_login
    from app.services.demo_seed import (
        DEMO_PERSONAS,
        ensure_demo_staff,
        ensure_demo_admin_phones,
    )
    from app.security.staff_auth import load_principal_for_account
    from app.models import StaffAccount
    from sqlmodel import select

    access_ctl.assert_console_open()
    limit_login(request, username=(body.username or ""))
    if settings.is_prod:
        raise HTTPException(400, "请使用微信扫码登录")

    ensure_demo_admin_phones()
    await ensure_demo_staff(session)

    u = (body.username or "").strip() or "admin"
    # 配置账号名：有口令则校验后进示例全集；空口令视为点选示例「admin」
    if u == settings.staff_username:
        if body.password and not verify_staff_password(body.password):
            raise HTTPException(401, "用户名或口令错误")
        u = "admin"

    meta = DEMO_PERSONAS.get(u.lower()) or DEMO_PERSONAS.get(u) or {}
    phone = normalize_phone(meta.get("phone") or u)
    acc = (await session.exec(select(StaffAccount).where(StaffAccount.phone == phone))).first()
    if acc is None:
        raise HTTPException(400, "账号不存在")
    try:
        principal = await load_principal_for_account(session, acc)
    except HTTPException as exc:
        raise HTTPException(400, exc.detail) from exc
    if principal.is_admin:
        principal.active_store_id = None
    access_ctl.assert_access_window(access_ctl.role_key_for_principal(principal))
    token = await register_staff_session(session, principal, request=request)
    await _log(session, principal.actor, "staff_demo_login", detail=u)
    return StaffTokenOut(access_token=token)


@router.post("/wx-login")
async def wx_login(
    body: StaffWxLoginBody,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """小程序/扫码：wx.login code；未绑定时才需要 phone_code（getPhoneNumber）。"""
    from app.services.wechat import code2session, get_phone_number

    access_ctl.assert_console_open()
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
    token, meta = await staff_svc.bind_openid_and_login(
        session, openid=openid, phone=phone, request=request
    )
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
async def create_login_ticket(request: Request, session: AsyncSession = Depends(get_session)):
    """创建登录票据并返回小程序码（扫码进店员登录页，授权手机号匹配身份）。"""
    import base64

    from app.services import wechat as wechat_svc
    from app.services.rate_limit import limit_login
    from loguru import logger

    access_ctl.assert_console_open()
    limit_login(request)
    ticket = await staff_svc.create_login_ticket(session)
    qr_png_base64 = ""
    qr_error = ""
    try:
        png = await wechat_svc.get_wxa_code_unlimited(scene=str(ticket.id))
        qr_png_base64 = base64.b64encode(png).decode("ascii")
    except Exception as exc:
        # 对外不暴露配置细节（appid/secret 等）
        logger.warning("login-ticket 小程序码: {}", exc)
        qr_error = "暂时无法生成登录码，请稍后重试"
    return {
        "ticket_id": ticket.id,
        "expires_at": ticket.expires_at,
        "qr_png_base64": qr_png_base64,
        "qr_error": qr_error,
    }


@router.get("/login-ticket/{ticket_id}")
async def poll_login_ticket(ticket_id: str, session: AsyncSession = Depends(get_session)):
    from app.services.rate_limit import limit_ticket_poll

    limit_ticket_poll(ticket_id)
    return await staff_svc.poll_login_ticket(session, ticket_id)


@router.get("/me")
async def me(staff: StaffPrincipal = Depends(current_staff)):
    from app.config import settings

    if staff.in_teacher_console and not staff.can_store_ops() and not staff.in_platform_console:
        console = "teacher"
        acting = "teacher"
    elif staff.in_platform_console:
        console = "platform"
        acting = "admin"
    else:
        console = "store"
        acting = staff.acting_store_role() or staff.kind
    is_manager = staff.legacy or staff.is_store_manager()
    return {
        "username": staff.phone or staff.openid or settings.staff_username,
        "actor": staff.actor,
        "display_name": staff.display_label,
        "role": "staff",
        "staff_role": acting,
        "console": console,
        "is_admin": staff.is_admin,
        "legacy": staff.legacy,
        "phone": staff.phone,
        "store_ids": staff.store_ids,
        "store_roles": staff.store_roles,
        "active_store_id": staff.active_store_id,
        "teacher_id": staff.teacher_id,
        "is_teacher": staff.is_teacher,
        "is_prod": bool(settings.is_prod),
        "can_edit_price": staff.can_edit_price(staff.active_store_id),
        # 平台端：门店开通 + 店长；门店端：本店运维
        "can_manage_stores": staff.in_platform_console,
        "can_manage_staff": staff.in_platform_console or is_manager,
        "can_assign_manager": staff.can_assign_manager(),
        "can_assign_ops": staff.can_assign_ops(),
        "can_store_ops": staff.can_store_ops(),
        # 系统运维页仅平台端
        "can_ops": staff.in_platform_console,
    }


@router.get("/staff-accounts")
async def admin_list_staff(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    staff.require_staff_manage()
    items = await staff_svc.list_accounts(session)
    if staff.legacy or staff.is_admin:
        return {"items": items}
    managed = set(staff.managed_store_ids())
    filtered = []
    for acc in items:
        if acc.get("is_admin"):
            continue
        roles = [r for r in (acc.get("roles") or []) if int(r["store_id"]) in managed]
        if not roles:
            continue
        filtered.append({**acc, "roles": roles})
    return {"items": filtered}


@router.post("/staff-accounts")
async def admin_upsert_staff_role(
    body: StaffRoleUpsertBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services.rate_limit import limit_staff_write

    limit_staff_write(staff.actor)
    staff.require_staff_manage(body.store_id)
    # 管理员独占店长许可；店长只能配置本店运维
    if staff.legacy:
        pass
    elif staff.is_admin:
        if body.role != "manager":
            raise HTTPException(403, "管理员只能许可店长")
    else:
        if body.role != "ops":
            raise HTTPException(403, "店长只能为本店配置运维")
        if not staff.can_manage_staff_for(body.store_id):
            raise HTTPException(403, "无权管理该门店店员")
        # 禁止店长把已有店长降为运维
        existing_acc = (
            await session.exec(
                select(StaffAccount).where(StaffAccount.phone == normalize_phone(body.phone))
            )
        ).first()
        if existing_acc:
            ex_role = (
                await session.exec(
                    select(StaffStoreRole).where(
                        StaffStoreRole.account_id == existing_acc.id,
                        StaffStoreRole.store_id == body.store_id,
                    )
                )
            ).first()
            if ex_role and ex_role.role == "manager":
                raise HTTPException(403, "无权变更店长角色，请联系管理员")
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
    # 删除整账号仅平台端；店长通过删除角色解除本店运维
    staff.require_platform_console()
    await staff_svc.delete_account(session, account_id)
    await _log(session, staff.actor, "staff_account_delete", ref_type="staff", ref_id=str(account_id))
    return {"ok": True}


@router.delete("/staff-roles/{role_id}")
async def admin_delete_staff_role(
    role_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    row = await session.get(StaffStoreRole, role_id)
    if row is None:
        raise HTTPException(404, "角色不存在")
    staff.require_staff_manage(int(row.store_id))
    if not (staff.legacy or staff.is_admin):
        if row.role != "ops":
            raise HTTPException(403, "店长只能移除本店运维")
    await staff_svc.delete_store_role(session, role_id)
    await _log(session, staff.actor, "staff_role_delete", ref_type="staff_role", ref_id=str(role_id))
    return {"ok": True}


@router.get("/rooms")
async def list_rooms(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(store_ops_staff),
):
    result = await session.exec(select(Room).order_by(Room.id))
    return {"items": [room_public_dict(r) for r in result.all()]}


@router.patch("/rooms/{room_id}")
async def update_room(
    room_id: int,
    body: RoomUpdateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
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
    _invalidate_live_caches()
    return room_public_dict(room)


@router.get("/bookings")
async def list_bookings(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
    q: str = "",
    status: str | None = None,
    sort: str = "start_ts",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    page, page_size = _page_args(page, page_size)
    filters = []
    room_id = await _active_room_id(session, staff)
    if room_id is not None:
        filters.append(Booking.room_id == room_id)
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


def _invalidate_live_caches() -> None:
    from app.services.ttl_cache import cache

    cache.invalidate_prefix("admin:business:")
    cache.invalidate_prefix("admin:occupancy:")
    cache.invalidate_prefix("admin:stats:")


@router.post("/bookings/{booking_id}/cancel", response_model=BookingOut)
async def cancel_booking(
    booking_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.services.rate_limit import limit_staff_write

    limit_staff_write(staff.actor)
    b = await cancel_booking_staff(session, booking_id)
    _invalidate_live_caches()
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
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.services.rate_limit import limit_staff_write

    limit_staff_write(staff.actor)
    b = await confirm_booking_staff(session, booking_id)
    _invalidate_live_caches()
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
    _: StaffPrincipal = Depends(store_ops_staff),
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
    pairs = list(result.all())
    summaries = await shop_svc.users_entitlement_summaries(
        session, [int(u.id or 0) for u, _ in pairs if u.id]
    )
    items = []
    for u, acc in pairs:
        summary = summaries.get(int(u.id or 0), {})
        items.append(
            {
                "id": u.id,
                "nickname": u.nickname,
                "phone": u.phone,
                "face_status": u.face_status,
                "balance_minutes": acc.balance_minutes if acc else 0,
                "frozen_minutes": acc.frozen_minutes if acc else 0,
                "created_at": u.created_at,
                "session_remaining": summary.get("session_remaining", 0),
                "subscription_active": summary.get("subscription_active", False),
                "subscription_expire_ts": summary.get("subscription_expire_ts"),
                "course_pack_active": summary.get("course_pack_active", False),
                "course_pack_expire_ts": summary.get("course_pack_expire_ts"),
            }
        )
    await session.commit()
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.post("/ledger/grant")
async def grant_minutes(
    body: GrantMinutesBody,
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(store_ops_staff),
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
    _: StaffPrincipal = Depends(store_ops_staff),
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
    coupons = list(result.all())
    pids = [int(c.product_id) for c in coupons if c.product_id]
    products = {}
    if pids:
        for p in (await session.exec(select(Product).where(col(Product.id).in_(pids)))).all():
            if p.id is not None:
                products[p.id] = p
    items = []
    for c in coupons:
        prod = products.get(int(c.product_id)) if c.product_id else None
        mode = getattr(c, "grant_mode", None) or "code"
        items.append(
            {
                "id": c.id,
                "code": c.code or "",
                "title": c.title,
                "gift_minutes": c.gift_minutes,
                "product_id": c.product_id,
                "product_title": prod.title if prod else None,
                "product_kind": prod.kind if prod else None,
                "grant_mode": mode,
                "calendar_md": getattr(c, "calendar_md", "") or "",
                "invite_reward_invitee": bool(getattr(c, "invite_reward_invitee", False)),
                "invitee_product_id": getattr(c, "invitee_product_id", None),
                "is_demo": bool(getattr(c, "is_demo", False)),
                "legacy": bool(c.gift_minutes and not c.product_id),
                "enabled": c.enabled,
            }
        )
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


def _coupon_public(c: Coupon, prod: Product | None = None) -> dict:
    return {
        "id": c.id,
        "code": c.code or "",
        "title": c.title,
        "gift_minutes": c.gift_minutes,
        "product_id": c.product_id,
        "product_title": prod.title if prod else None,
        "product_kind": prod.kind if prod else None,
        "grant_mode": getattr(c, "grant_mode", None) or "code",
        "calendar_md": getattr(c, "calendar_md", "") or "",
        "invite_reward_invitee": bool(getattr(c, "invite_reward_invitee", False)),
        "invitee_product_id": getattr(c, "invitee_product_id", None),
        "is_demo": bool(getattr(c, "is_demo", False)),
        "enabled": c.enabled,
    }


@router.post("/coupons")
async def create_coupon(
    body: CouponCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.services.rate_limit import limit_staff_write

    limit_staff_write(staff.actor)
    mode = (body.grant_mode or "code").strip()
    if mode not in ("code", "register", "calendar", "invite", "discount", "rank_reward"):
        raise HTTPException(400, "grant_mode 无效")
    if mode in ("discount", "rank_reward"):
        raise HTTPException(400, "该活动类型为扩展位，本期仅支持赠送类")
    if body.product_id is None and body.gift_minutes <= 0:
        raise HTTPException(400, "请绑定天卡或订阅")
    if body.product_id:
        p = await session.get(Product, body.product_id)
        if p is None or p.kind not in ("session_pack", "subscription"):
            raise HTTPException(400, "仅可绑定天卡或订阅")
    code = (body.code or "").strip()
    calendar_md = (body.calendar_md or "").strip()
    if mode == "code":
        if not code:
            raise HTTPException(400, "请填写券码")
        existing = await session.exec(select(Coupon).where(Coupon.code == code))
        if existing.first():
            raise HTTPException(409, "优惠券码已存在")
    elif mode == "calendar":
        if len(calendar_md) != 5 or calendar_md[2] != "-":
            raise HTTPException(400, "定期日期须为 MM-DD，例如 01-01")
        if not code:
            code = f"CAL-{calendar_md}"
    elif mode == "invite":
        if not code:
            code = f"INV-{uuid.uuid4().hex[:8].upper()}"
    else:
        if not code:
            code = f"REG-{uuid.uuid4().hex[:8].upper()}"
    row = Coupon(
        code=code,
        title=body.title.strip(),
        gift_minutes=0 if body.product_id else body.gift_minutes,
        product_id=body.product_id,
        grant_mode=mode,
        calendar_md=calendar_md if mode == "calendar" else "",
        invite_reward_invitee=bool(getattr(body, "invite_reward_invitee", False)),
        invitee_product_id=getattr(body, "invitee_product_id", None),
        is_demo=bool(getattr(body, "is_demo", False)),
        enabled=body.enabled,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return _coupon_public(row)


@router.patch("/coupons/{coupon_id}")
async def patch_coupon(
    coupon_id: int,
    body: CouponCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.services.rate_limit import limit_staff_write

    limit_staff_write(staff.actor)
    row = await session.get(Coupon, coupon_id)
    if row is None:
        raise HTTPException(404, "优惠券不存在")
    if body.title:
        row.title = body.title
    if body.code is not None and body.code.strip():
        row.code = body.code.strip()
    if body.product_id is not None:
        row.product_id = body.product_id
    if body.grant_mode:
        if body.grant_mode not in ("code", "register", "calendar"):
            raise HTTPException(400, "grant_mode 无效")
        row.grant_mode = body.grant_mode
    if body.calendar_md is not None:
        row.calendar_md = body.calendar_md.strip()
    row.enabled = body.enabled
    await session.commit()
    return _coupon_public(row)


@router.get("/vouchers")
async def list_vouchers_gone():
    raise HTTPException(410, "自建券已下线，请使用「活动」")


@router.post("/vouchers")
async def create_voucher_gone():
    raise HTTPException(410, "自建券已下线，请使用「活动」")


@router.post("/vouchers/{voucher_id}/void")
async def void_voucher_gone(voucher_id: int):
    raise HTTPException(410, "自建券已下线")


@router.get("/store-options")
async def admin_store_options(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(current_staff),
):
    """侧栏切换门店：所有已鉴权店员看到同一份全部门店名单（id/name）。"""
    await stores_svc.ensure_default_store(session)
    items = await stores_svc.list_stores(session, enabled_only=False)
    return {"items": [{"id": s.id, "name": s.name} for s in items if s.id is not None]}


@router.get("/admins/online")
async def admins_online(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(platform_admin),
):
    """配置中的管理员手机号 + 当前有效会话（在线）。管理员与门店无关。"""
    from app.models import StaffSession
    from app.security.staff_auth import is_admin_phone, normalize_phone

    now = time.time()
    phones = []
    seen = set()
    for raw in list(settings.admin_phones or []) + (
        ["13000000001", "13800000001"] if not settings.is_prod else []
    ):
        p = normalize_phone(raw)
        if not p or p in seen:
            continue
        if is_admin_phone(p):
            seen.add(p)
            phones.append(p)

    rows = list(
        (
            await session.exec(
                select(StaffSession)
                .where(
                    StaffSession.revoked == False,  # noqa: E712
                    StaffSession.expires_at > now,
                    StaffSession.role_key == "admin",
                )
                .order_by(col(StaffSession.last_seen_at).desc())
                .limit(100)
            )
        ).all()
    )
    from app.security.staff_auth import format_actor_display, mask_phone

    online_by_phone: dict[str, dict] = {}
    for r in rows:
        # actor 形如 phone:admin:store=*
        who = (r.actor or "").split(":", 1)[0]
        phone = normalize_phone(who) if who and who[0].isdigit() else ""
        if not phone and r.actor.startswith("legacy:"):
            phone = "legacy"
        if phone and phone not in online_by_phone:
            online_by_phone[phone] = {
                "phone": phone if phone != "legacy" else "",
                "phone_mask": mask_phone(phone) if phone != "legacy" else "",
                "label": format_actor_display(r.actor or ""),
                "actor": r.actor,
                "last_seen_at": r.last_seen_at,
                "ip": r.ip,
                "is_self": bool(staff.session_jti and r.jti == staff.session_jti),
            }

    configured = []
    for p in phones:
        hit = online_by_phone.pop(p, None)
        configured.append(
            {
                "phone": p,
                "phone_mask": mask_phone(p),
                "label": f"管理员 · {mask_phone(p)}",
                "online": hit is not None,
                "last_seen_at": hit["last_seen_at"] if hit else None,
                "ip": hit["ip"] if hit else "",
                "is_self": bool(hit and hit.get("is_self")),
            }
        )
    # 会话里有、但不在配置列表的管理员（排除已废弃的 legacy）
    extras = [x for x in online_by_phone.values() if x.get("phone")]
    return {
        "configured": configured,
        "online_extra": extras,
        "online_count": sum(1 for c in configured if c["online"]) + len(extras),
        "concurrency_note": "",
    }


@router.get("/stores")
async def admin_list_stores(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    """门店表：基础字段 + 简略状态/近7日预约趋势（批量查询，禁止 N+1）。"""
    await stores_svc.ensure_default_store(session)
    items = await stores_svc.list_stores(session, enabled_only=False)
    allowed = staff.filter_store_ids()
    if allowed is not None:
        items = [s for s in items if s.id in allowed]

    now = time.time()
    day = 86400.0
    start7 = now - 7 * day
    store_ids = [int(s.id) for s in items if s.id is not None]
    room_ids = sorted({int(s.room_id) for s in items if s.room_id})

    hb_map: dict[int, CenterHeartbeat] = {}
    mgr_ids: set[int] = set()
    series_by_room: dict[int, list[int]] = {rid: [0] * 7 for rid in room_ids}

    if store_ids:
        for hb in (
            await session.exec(select(CenterHeartbeat).where(col(CenterHeartbeat.id).in_(store_ids)).limit(200))
        ).all():
            if hb.id is not None:
                hb_map[int(hb.id)] = hb
        for sid in (
            await session.exec(
                select(StaffStoreRole.store_id).where(
                    StaffStoreRole.role == "manager",
                    col(StaffStoreRole.store_id).in_(store_ids),
                ).limit(500)
            )
        ).all():
            mgr_ids.add(int(sid))

    if room_ids:
        for room_id, created_at in (
            await session.exec(
                select(Booking.room_id, Booking.created_at)
                .where(Booking.created_at >= start7, col(Booking.room_id).in_(room_ids))
                .limit(5000)
            )
        ).all():
            rid = int(room_id)
            buckets = series_by_room.get(rid)
            if buckets is None:
                continue
            idx = int((float(created_at) - start7) // day)
            if 0 <= idx < 7:
                buckets[idx] += 1

    out = []
    for s in items:
        d = stores_svc.store_admin_dict(s)
        sid = int(s.id or 0)
        hb = hb_map.get(sid)
        online = bool(hb and hb.ts and now - float(hb.ts) < 120)
        series = series_by_room.get(int(s.room_id), [0] * 7)
        d["center_online"] = online
        d["has_manager"] = sid in mgr_ids
        d["hot_persons"] = int(hb.hot_persons) if hb else 0
        d["heartbeat_at"] = float(hb.ts) if hb else 0
        d["bookings_7d"] = series
        d["bookings_today"] = series[-1] if series else 0
        out.append(d)
    return {"items": out}


@router.post("/stores")
async def admin_create_store(
    body: StoreCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    staff.require_platform_console()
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
    """平台端可改任意店；门店端可改本店资料（不可改 HMAC / 上下架）。"""
    data = body.model_dump(exclude_unset=True)
    if staff.in_platform_console:
        pass
    else:
        staff.require_store_mutate(store_id)
        data.pop("hmac_secret", None)
        data.pop("enabled", None)
        data.pop("room_id", None)
    row = await stores_svc.update_store(session, store_id, data)
    from app.services.ttl_cache import cache

    cache.invalidate_prefix("admin:occupancy:")
    cache.invalidate_prefix("catalog:stores")
    await _log(session, staff.actor, "store_update", ref_type="store", ref_id=str(store_id))
    return stores_svc.store_admin_dict(row)


@router.get("/products")
async def admin_list_products(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(store_ops_staff),
):
    from app.services.ttl_cache import cache

    hit = cache.get("catalog:products")
    if isinstance(hit, dict):
        return hit
    stores = await stores_svc.list_stores(session, enabled_only=True)
    items = await shop_svc.list_products(session, enabled_only=False)
    payload = {
        "items": [shop_svc.product_public(p, store_count=len(stores)) for p in items],
        "store_count": len(stores),
    }
    cache.set("catalog:products", payload, 30)
    return payload


@router.post("/products")
async def admin_create_product(
    body: ProductCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    # 新建商品含定价：仅店长（或 legacy）
    sid = staff.active_store_id or (staff.store_ids[0] if staff.store_ids else 1)
    staff.require_price_edit(sid)
    row = await shop_svc.create_product(session, **body.model_dump())
    from app.services.ttl_cache import cache

    cache.delete("catalog:products")
    await _log(session, staff.actor, "product_create", ref_type="product", ref_id=str(row.id))
    return shop_svc.product_public(row)


@router.patch("/products/{product_id}")
async def admin_patch_product(
    product_id: int,
    body: ProductUpdateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    data = body.model_dump(exclude_unset=True)
    sid = staff.active_store_id or (staff.store_ids[0] if staff.store_ids else 1)
    # 商品新建/改价/改结构：仅店长（运维不可；平台管理员也不做单店定价）
    staff.require_price_edit(sid)
    row = await shop_svc.update_product(session, product_id, data)
    from app.services.ttl_cache import cache

    cache.delete("catalog:products")
    await _log(session, staff.actor, "product_update", ref_type="product", ref_id=str(product_id))
    return shop_svc.product_public(row)


@router.get("/product-orders")
async def list_product_orders(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
    q: str = "",
    status: str | None = None,
    pay_status: str | None = None,
    user_id: int | None = None,
    sort: str = "id",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    from app.models import ProductOrder, RefundRequest, User

    page, page_size = _page_args(page, page_size)
    filters = []
    if user_id is not None:
        filters.append(ProductOrder.user_id == int(user_id))
    if status:
        filters.append(ProductOrder.status == status)
    if pay_status:
        filters.append(ProductOrder.pay_status == pay_status)
    if q.strip():
        like = f"%{q.strip()}%"
        from sqlalchemy import String, cast

        filters.append(
            or_(
                ProductOrder.wx_out_trade_no.like(like),  # type: ignore[attr-defined]
                cast(ProductOrder.user_id, String).like(like),
                cast(ProductOrder.id, String).like(like),
            )
        )
    from sqlalchemy import and_ as _and

    where_clause = _and(*filters) if filters else True
    sort_col = {
        "id": ProductOrder.id,
        "amount_fen": ProductOrder.amount_fen,
        "status": ProductOrder.status,
        "created_at": ProductOrder.created_at,
    }.get(sort, ProductOrder.id)
    order_by = sort_col.asc() if order == "asc" else sort_col.desc()
    total = (await session.exec(select(func.count()).select_from(ProductOrder).where(where_clause))).one()
    rows = list(
        (
            await session.exec(
                select(ProductOrder)
                .where(where_clause)
                .order_by(order_by)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    order_ids = [int(o.id) for o in rows if o.id]
    user_ids = sorted({int(o.user_id) for o in rows if o.user_id})
    users_by_id: dict[int, User] = {}
    if user_ids:
        for u in (await session.exec(select(User).where(col(User.id).in_(user_ids)))).all():
            if u.id is not None:
                users_by_id[int(u.id)] = u
    refunds_by_order: dict[int, list] = {oid: [] for oid in order_ids}
    if order_ids:
        for r in (
            await session.exec(select(RefundRequest).where(col(RefundRequest.order_id).in_(order_ids)))
        ).all():
            refunds_by_order.setdefault(int(r.order_id), []).append(r)
    items = []
    for o in rows:
        d = await shop_svc.order_public(session, o)
        user = users_by_id.get(int(o.user_id))
        d["user_nickname"] = user.nickname if user else ""
        refunds = refunds_by_order.get(int(o.id or 0), [])
        d["refunds"] = [
            {"id": r.id, "status": r.status, "approved_fen": r.approved_fen, "requested_fen": r.requested_fen}
            for r in refunds
        ]
        items.append(d)
    return {"items": items, "total": int(total or 0), "page": page, "page_size": page_size}


@router.get("/product-orders/{order_id}")
async def get_product_order(
    order_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.models import ProductOrder, RefundRequest, User, Entitlement
    from app.services import refunds as refund_svc

    order = await session.get(ProductOrder, order_id)
    if order is None:
        raise HTTPException(404, "订单不存在")
    d = await shop_svc.order_public(session, order)
    user = await session.get(User, order.user_id)
    d["user_nickname"] = user.nickname if user else ""
    d["user_id"] = order.user_id
    ents = list((await session.exec(select(Entitlement).where(Entitlement.order_id == order_id))).all())
    d["entitlements"] = [
        {"id": e.id, "kind": e.kind, "status": e.status, "remaining": e.remaining, "expire_ts": e.expire_ts}
        for e in ents
    ]
    refunds = list((await session.exec(select(RefundRequest).where(RefundRequest.order_id == order_id))).all())
    d["refunds"] = [refund_svc.refund_public(r) for r in refunds]
    return d


@router.get("/campaigns")
async def list_campaigns(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
    q: str = "",
    enabled: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return await list_coupons(
        session=session, staff=staff, q=q, enabled=enabled, sort="id", order="desc", page=page, page_size=page_size
    )


@router.post("/campaigns")
async def create_campaign(
    body: CouponCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    return await create_coupon(body=body, session=session, staff=staff)


@router.patch("/campaigns/{coupon_id}")
async def patch_campaign(
    coupon_id: int,
    body: CouponCreateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    return await patch_coupon(coupon_id=coupon_id, body=body, session=session, staff=staff)


@router.get("/refunds")
async def list_refunds(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    from app.models import RefundRequest
    from app.services import refunds as refund_svc

    page, page_size = _page_args(page, page_size)
    filters = []
    if status:
        filters.append(RefundRequest.status == status)
    from sqlalchemy import and_ as _and

    where_clause = _and(*filters) if filters else True
    total = (await session.exec(select(func.count()).select_from(RefundRequest).where(where_clause))).one()
    rows = list(
        (
            await session.exec(
                select(RefundRequest)
                .where(where_clause)
                .order_by(RefundRequest.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    return {
        "items": [refund_svc.refund_public(r) for r in rows],
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
    }


@router.post("/refunds/{refund_id}/decide")
async def decide_refund(
    refund_id: int,
    body: dict,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.services import refunds as refund_svc
    from app.schemas import RefundDecideBody

    parsed = RefundDecideBody(**body)
    out = await refund_svc.staff_decide_refund(
        session,
        refund_id,
        action=parsed.action,
        approved_fen=parsed.approved_fen,
        note=parsed.note,
        actor=staff.actor,
    )
    await _log(session, staff.actor, "refund_" + parsed.action, ref_type="refund", ref_id=str(refund_id))
    return out


@router.get("/sessions")
async def list_sessions(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    """管理员看全部；其余看本账号。"""
    from app.models import StaffSession

    q = select(StaffSession).order_by(col(StaffSession.created_at).desc()).limit(200)
    if not (staff.is_admin or staff.legacy):
        if staff.account_id is not None:
            q = q.where(StaffSession.account_id == staff.account_id)
        else:
            q = q.where(StaffSession.actor == staff.actor)
    rows = (await session.exec(q)).all()
    self_jti = staff.session_jti
    return {
        "items": [
            {
                "jti": r.jti,
                "account_id": r.account_id,
                "actor": r.actor,
                "role_key": r.role_key,
                "created_at": r.created_at,
                "expires_at": r.expires_at,
                "revoked": r.revoked,
                "user_agent": r.user_agent,
                "ip": r.ip,
                "last_seen_at": r.last_seen_at,
                "is_self": bool(self_jti and r.jti == self_jti),
            }
            for r in rows
        ]
    }


@router.post("/sessions/{jti}/revoke")
async def revoke_session(
    jti: str,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.models import StaffSession

    row = await session.get(StaffSession, jti)
    if row is None:
        raise HTTPException(404, "会话不存在")
    if not (staff.is_admin or staff.legacy):
        if staff.account_id is not None and row.account_id != staff.account_id:
            raise HTTPException(403, "无权撤销该会话")
        if staff.account_id is None and row.actor != staff.actor:
            raise HTTPException(403, "无权撤销该会话")
    if staff.session_jti and jti == staff.session_jti:
        raise HTTPException(400, "不能撤销当前会话，请退出登录")
    row.revoked = True
    await session.commit()
    await _log(session, staff.actor, "session_revoke", ref_type="staff_session", ref_id=jti)
    return {"ok": True}


@router.post("/sessions/revoke-others")
async def revoke_other_sessions(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.models import StaffSession

    self_jti = staff.session_jti
    q = select(StaffSession).where(StaffSession.revoked == False)  # noqa: E712
    if staff.account_id is not None:
        q = q.where(StaffSession.account_id == staff.account_id)
    else:
        q = q.where(StaffSession.actor == staff.actor)
    rows = (await session.exec(q)).all()
    n = 0
    for r in rows:
        if self_jti and r.jti == self_jti:
            continue
        r.revoked = True
        n += 1
    await session.commit()
    await _log(session, staff.actor, "session_revoke_others", detail=f"n={n}")
    return {"ok": True, "revoked": n}


@router.post("/product-orders/{order_id}/void")
async def admin_void_product_order(
    order_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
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
    _: StaffPrincipal = Depends(store_ops_staff),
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
    staff: StaffPrincipal = Depends(store_ops_staff),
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
    staff: StaffPrincipal = Depends(store_ops_staff),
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
async def admin_courses(session: AsyncSession = Depends(get_session), _: StaffPrincipal = Depends(store_ops_staff)):
    items = await learn_svc.list_courses(session, enabled_only=False)
    return {"items": [learn_svc.course_public(c) for c in items]}


@router.post("/courses")
async def admin_create_course(
    body: _CourseBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    row = await learn_svc.admin_create_course(session, **body.model_dump())
    await _log(session, staff.actor, "course_create", ref_type="course", ref_id=str(row.id))
    return learn_svc.course_public(row)


@router.patch("/courses/{course_id}")
async def admin_patch_course(
    course_id: int,
    body: _CourseBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    row = await learn_svc.admin_update_course(session, course_id, body.model_dump(exclude_unset=True))
    await _log(session, staff.actor, "course_update", ref_type="course", ref_id=str(course_id))
    return learn_svc.course_public(row)


@router.get("/courses/{course_id}/materials")
async def admin_course_materials(
    course_id: int,
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(store_ops_staff),
):
    mats = await learn_svc.admin_list_materials(session, course_id)
    return {"items": [learn_svc.material_public(m, locked=False) for m in mats]}


@router.post("/materials")
async def admin_create_material(
    body: _MaterialBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    row = await learn_svc.admin_create_material(session, **body.model_dump())
    await _log(session, staff.actor, "material_create", ref_type="material", ref_id=str(row.id))
    return learn_svc.material_public(row, locked=False)


@router.patch("/materials/{material_id}")
async def admin_patch_material(
    material_id: int,
    body: _MaterialBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    data = body.model_dump(exclude_unset=True)
    data.pop("course_id", None)
    row = await learn_svc.admin_update_material(session, material_id, data)
    await _log(session, staff.actor, "material_update", ref_type="material", ref_id=str(material_id))
    return learn_svc.material_public(row, locked=False)


@router.get("/quizzes")
async def admin_quizzes(session: AsyncSession = Depends(get_session), _: StaffPrincipal = Depends(store_ops_staff)):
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
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    row = await learn_svc.admin_create_quiz(session, **body.model_dump())
    await _log(session, staff.actor, "quiz_create", ref_type="quiz", ref_id=str(row.id))
    return learn_svc.quiz_public(row, locked=False)


@router.patch("/quizzes/{quiz_id}")
async def admin_patch_quiz(
    quiz_id: int,
    body: _QuizBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    row = await learn_svc.admin_update_quiz(session, quiz_id, body.model_dump(exclude_unset=True))
    await _log(session, staff.actor, "quiz_update", ref_type="quiz", ref_id=str(quiz_id))
    return learn_svc.quiz_public(row, locked=False)


@router.get("/quizzes/{quiz_id}/questions")
async def admin_quiz_questions(
    quiz_id: int,
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(store_ops_staff),
):
    qs = await learn_svc.admin_list_questions(session, quiz_id)
    return {"items": [learn_svc.question_public(q, with_answer=True) for q in qs]}


@router.post("/quizzes/{quiz_id}/import")
async def admin_import_questions(
    quiz_id: int,
    body: _ImportBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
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


def _day_bucket_ts(ts: float, day0: float) -> float:
    """落在 day0 起第几天的结束时刻（用于 series label）。"""
    day = 86400
    i = int((ts - day0) // day)
    return day0 + (i + 1) * day


@router.get("/stats")
async def stats(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.services.ttl_cache import cache

    store_key = staff.active_store_id or "*"
    cache_key = f"admin:stats:{store_key}"
    hit = cache.get(cache_key)
    if isinstance(hit, dict):
        return hit

    now = time.time()
    day = 86400
    start7 = now - 7 * day
    room_id = await _active_room_id(session, staff)

    booking_q = select(Booking.created_at).where(Booking.created_at >= start7)
    if room_id is not None:
        booking_q = booking_q.where(Booking.room_id == room_id)
    # 上限避免 7 日高流量时全表扫描进内存
    _cap = 5000
    booking_ts = list((await session.exec(booking_q.limit(_cap))).all())

    grant_rows = list(
        (
            await session.exec(
                select(LedgerEntry.created_at, LedgerEntry.delta)
                .where(
                    LedgerEntry.kind == "staff_grant",
                    LedgerEntry.created_at >= start7,
                )
                .limit(_cap)
            )
        ).all()
    )
    deduct_rows = list(
        (
            await session.exec(
                select(LedgerEntry.created_at, LedgerEntry.delta)
                .where(
                    LedgerEntry.kind == "deduct",
                    LedgerEntry.created_at >= start7,
                )
                .limit(_cap)
            )
        ).all()
    )
    v_red_ts = list(
        (
            await session.exec(
                select(LedgerEntry.created_at)
                .where(
                    LedgerEntry.created_at >= start7,
                    LedgerEntry.idempotency_key.like("voucher:%"),  # type: ignore[attr-defined]
                )
                .limit(_cap)
            )
        ).all()
    )
    c_red_ts = list(
        (
            await session.exec(
                select(UserCoupon.created_at)
                .where(
                    UserCoupon.status == "used",
                    UserCoupon.created_at >= start7,
                )
                .limit(_cap)
            )
        ).all()
    )

    booking_series = []
    grant_series = []
    deduct_series = []
    redeem_series = []
    for i in range(6, -1, -1):
        b0 = now - (i + 1) * day
        b1 = now - i * day
        label_ts = b1
        booking_series.append(
            {"ts": label_ts, "count": sum(1 for t in booking_ts if b0 <= float(t) < b1)}
        )
        grant_series.append(
            {
                "ts": label_ts,
                "minutes": sum(int(d or 0) for t, d in grant_rows if b0 <= float(t) < b1),
            }
        )
        deduct_series.append(
            {
                "ts": label_ts,
                "minutes": abs(sum(int(d or 0) for t, d in deduct_rows if b0 <= float(t) < b1)),
            }
        )
        redeem_series.append(
            {
                "ts": label_ts,
                "count": sum(1 for t in v_red_ts if b0 <= float(t) < b1)
                + sum(1 for t in c_red_ts if b0 <= float(t) < b1),
            }
        )

    users = (await session.exec(select(func.count()).select_from(User))).one()
    active_q = select(func.count()).select_from(Booking).where(col(Booking.status).in_(["booked", "active"]))
    if room_id is not None:
        active_q = active_q.where(Booking.room_id == room_id)
    active_bookings = (await session.exec(active_q)).one()
    payload = {
        "users": int(users or 0),
        "active_bookings": int(active_bookings or 0),
        "bookings_7d": booking_series,
        "staff_grant_minutes_7d": grant_series,
        "deduct_minutes_7d": deduct_series,
        "redeems_7d": redeem_series,
    }
    cache.set(cache_key, payload, 60)
    return payload


async def _active_room_id(session: AsyncSession, staff: StaffPrincipal) -> int | None:
    """当前店 room；平台管理员未切店时不过滤。"""
    from app.services import stores as stores_svc

    if staff.active_store_id is None and (staff.legacy or staff.is_admin):
        return None
    sid = staff.active_store_id or (staff.store_ids[0] if staff.store_ids else None)
    if sid is None:
        return None
    store = await stores_svc.get_store(session, int(sid))
    return int(store.room_id)


@router.get("/settings", response_model=SiteSettingsOut)
async def get_settings(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(platform_admin),
):
    row = await site_settings.get_or_create(session)
    return SiteSettingsOut(**site_settings.public_dict(row))


@router.patch("/settings", response_model=SiteSettingsOut)
async def patch_settings(
    body: SiteSettingsUpdateBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(platform_admin),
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
    site_settings.invalidate_settings_cache()
    await _log(session, staff.actor, "settings_update", detail=",".join(data.keys()))
    return SiteSettingsOut(**site_settings.public_dict(row))


@router.get("/orders")
async def list_orders(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
    q: str = "",
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """订单=预约单（含分钟与状态），供营业核对。"""
    page, page_size = _page_args(page, page_size)
    filters = []
    room_id = await _active_room_id(session, staff)
    if room_id is not None:
        filters.append(Booking.room_id == room_id)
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
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    """营业摘要：Asia/Shanghai 今日/本周 + 利用率。"""
    from app.services.ttl_cache import cache

    store_key = staff.active_store_id or "*"
    cache_key = f"admin:business:{store_key}"
    hit = cache.get(cache_key)
    if isinstance(hit, dict):
        return hit

    cfg = await site_settings.get_or_create(session)
    day0, day1 = shanghai_day_bounds()
    week0, _week1 = shanghai_week_bounds()
    statuses = ["booked", "active", "done", "pending_confirm"]
    room_id = await _active_room_id(session, staff)

    async def _cnt_created(since: float, until: float | None, st: list[str]) -> int:
        q = select(func.count()).select_from(Booking).where(
            Booking.created_at >= since, col(Booking.status).in_(st)
        )
        if until is not None:
            q = q.where(Booking.created_at < until)
        if room_id is not None:
            q = q.where(Booking.room_id == room_id)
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

    today_q = select(func.coalesce(func.sum(Booking.minutes), 0)).where(
        col(Booking.status).in_(statuses),
        Booking.start_ts >= day0,
        Booking.start_ts < day1,
    )
    if room_id is not None:
        today_q = today_q.where(Booking.room_id == room_id)
    booked_minutes = int((await session.exec(today_q)).one() or 0)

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

    payload = {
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
    cache.set(cache_key, payload, 10)
    return payload


@router.get("/occupancy")
async def occupancy(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    """占用看板：有有效授权且未结束=占用中；开始前 lead 内=即将开始；否则空闲。门态单独。
    不缓存：总控心跳需即时反映。"""
    cfg = await site_settings.get_or_create(session)
    room_id = await _active_room_id(session, staff)
    if room_id is not None:
        room = await session.get(Room, room_id)
    else:
        room = (await session.exec(select(Room).where(Room.enabled == True))).first()  # noqa: E712
    now = time.time()
    lead = max(0, int(cfg.grant_window_lead_sec))
    grant_q = select(Grant).where(
        col(Grant.status).in_(["pending", "opened"]),
        Grant.window_end >= now,
        Grant.window_start <= now + lead,
    )
    if room is not None and room.id is not None:
        grant_q = grant_q.where(Grant.room_id == room.id)
    grants = (await session.exec(grant_q.limit(50))).all()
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
    sid = staff.active_store_id
    if sid is not None:
        hb = await session.get(CenterHeartbeat, int(sid))
        hb_rows = [hb] if hb else []
    else:
        hb_rows = list((await session.exec(select(CenterHeartbeat))).all())
    hb = max(hb_rows, key=lambda x: float(x.ts or 0)) if hb_rows else None
    center_online = bool(hb and hb.ts and now - hb.ts < 120)
    payload = {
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
    return payload


@router.get("/events")
async def list_events(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(store_ops_staff),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    action: str | None = None,
    q: str = "",
    sort: str = "ts",
    order: str = "desc",
):
    page, page_size = _page_args(page, page_size)
    filters = []
    if action:
        filters.append(AdminEvent.action == action)
    if q.strip():
        like = f"%{q.strip()}%"
        filters.append(or_(AdminEvent.action.like(like), AdminEvent.actor.like(like), AdminEvent.detail.like(like)))  # type: ignore[attr-defined]
    from sqlalchemy import and_ as _and

    where_clause = _and(*filters) if filters else True
    sort_col = {
        "ts": AdminEvent.ts,
        "action": AdminEvent.action,
        "id": AdminEvent.id,
    }.get(sort, AdminEvent.ts)
    order_by = sort_col.asc() if order == "asc" else sort_col.desc()
    total = (await session.exec(select(func.count()).select_from(AdminEvent).where(where_clause))).one()
    result = await session.exec(
        select(AdminEvent)
        .where(where_clause)
        .order_by(order_by)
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


class StaffDoorOpenBody(BaseModel):
    target: str = Field(default="gate", description="gate|inner")
    store_id: int | None = None


@router.post("/doors/open")
async def staff_open_door(
    body: StaffDoorOpenBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    """店长/运维远程开门：写入总控队列。"""
    from app.services import door_queue
    from app.services import stores as stores_svc

    sid = body.store_id or staff.active_store_id or (staff.store_ids[0] if staff.store_ids else None)
    if sid is None:
        raise HTTPException(400, "请先选择门店")
    staff.require_store_mutate(int(sid))
    store = await stores_svc.get_store(session, int(sid))
    out = await door_queue.enqueue_staff_open(
        session,
        int(store.room_id),
        target=body.target,
        actor=staff.actor,
    )
    if out.get("accepted"):
        await _log(
            session,
            staff.actor,
            "staff_door_open",
            detail=f"{body.target}:store={sid}",
            ref_type="door",
            ref_id=str(out.get("request_id") or ""),
        )
    return out


@router.get("/door-requests")
async def list_door_requests(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(store_ops_staff),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    status: str | None = None,
    q: str = "",
    sort: str = "id",
    order: str = "desc",
):
    from sqlalchemy import String, cast

    page, page_size = _page_args(page, page_size)
    filters = []
    if status:
        filters.append(DoorOpenRequest.status == status)
    if q.strip():
        like = f"%{q.strip()}%"
        filters.append(
            or_(
                DoorOpenRequest.grant_id.like(like),  # type: ignore[attr-defined]
                cast(DoorOpenRequest.user_id, String).like(like),
            )
        )
    from sqlalchemy import and_ as _and

    where_clause = _and(*filters) if filters else True
    sort_col = {
        "id": DoorOpenRequest.id,
        "status": DoorOpenRequest.status,
        "created_at": DoorOpenRequest.created_at,
    }.get(sort, DoorOpenRequest.id)
    order_by = sort_col.asc() if order == "asc" else sort_col.desc()
    total = (await session.exec(select(func.count()).select_from(DoorOpenRequest).where(where_clause))).one()
    result = await session.exec(
        select(DoorOpenRequest)
        .where(where_clause)
        .order_by(order_by)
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
    _: StaffPrincipal = Depends(store_ops_staff),
):
    today = date_overrides.day_str(time.time())
    rows = await date_overrides.list_upcoming(session, today, limit=120)
    return {"items": [date_overrides.override_public(r) for r in rows]}


@router.post("/date-overrides")
async def upsert_date_override(
    body: DateOverrideBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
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
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    ok = await date_overrides.delete_day(session, day)
    if not ok:
        raise HTTPException(404, "停约日不存在")
    await _log(session, staff.actor, "date_override_delete", detail=day, ref_id=day)
    return {"ok": True}


@router.get("/invoices")
async def list_invoices(
    session: AsyncSession = Depends(get_session),
    _: StaffPrincipal = Depends(store_ops_staff),
    status: str | None = None,
    q: str = "",
    sort: str = "id",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    page, page_size = _page_args(page, page_size)
    filters = []
    if status:
        filters.append(InvoiceRequest.status == status)
    if q.strip():
        like = f"%{q.strip()}%"
        filters.append(or_(InvoiceRequest.order_id.like(like), InvoiceRequest.title.like(like)))  # type: ignore[attr-defined]
    from sqlalchemy import and_ as _and

    where_clause = _and(*filters) if filters else True
    sort_col = {
        "id": InvoiceRequest.id,
        "order_id": InvoiceRequest.order_id,
        "title": InvoiceRequest.title,
        "status": InvoiceRequest.status,
        "created_at": InvoiceRequest.created_at,
    }.get(sort, InvoiceRequest.id)
    order_by = sort_col.asc() if order == "asc" else sort_col.desc()
    total = (await session.exec(select(func.count()).select_from(InvoiceRequest).where(where_clause))).one()
    result = await session.exec(
        select(InvoiceRequest)
        .where(where_clause)
        .order_by(order_by)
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
            "ref_type": getattr(r, "ref_type", None) or "booking",
            "ref_id": getattr(r, "ref_id", None) or r.order_id,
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
    staff: StaffPrincipal = Depends(store_ops_staff),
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


def _count_dir_files(path, *, limit: int = 5000) -> int:
    """计数目录文件，有上限，避免大量文件时全量加载。"""
    import os

    if not path.exists():
        return 0
    n = 0
    try:
        with os.scandir(path) as it:
            for entry in it:
                if entry.is_file(follow_symlinks=False):
                    n += 1
                    if n >= limit:
                        return n
    except OSError:
        return n
    return n


@router.get("/platform-dashboard")
async def platform_dashboard(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(platform_admin),
):
    """管理员中控：一次聚合，短缓存，禁止前端多次列表拼装。"""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.models import InvoiceRequest, StaffSession, StaffStoreRole, Store
    from app.services.rate_limit import limit_staff_read
    from app.services.ttl_cache import cache

    limit_staff_read(staff.actor, bucket="dashboard")
    hit = cache.get("admin:platform-dashboard")
    if isinstance(hit, dict):
        return hit

    now = time.time()
    try:
        tz = ZoneInfo(settings.timezone or "Asia/Shanghai")
    except Exception:
        tz = ZoneInfo("Asia/Shanghai")
    local = datetime.now(tz)
    day_start = datetime(local.year, local.month, local.day, tzinfo=tz).timestamp()

    stores = list((await session.exec(select(Store).order_by(Store.id).limit(200))).all())
    manager_rows = list(
        (
            await session.exec(
                select(StaffStoreRole.store_id).where(StaffStoreRole.role == "manager").limit(500)
            )
        ).all()
    )
    manager_store_ids = {int(sid) for sid in manager_rows}
    hb_rows = list((await session.exec(select(CenterHeartbeat).limit(200))).all())
    hb_map = {int(hb.id): hb for hb in hb_rows if hb.id is not None}

    today_bookings = int(
        (
            await session.exec(
                select(func.count()).select_from(Booking).where(Booking.created_at >= day_start)
            )
        ).one()
        or 0
    )
    pending_confirm = int(
        (
            await session.exec(
                select(func.count())
                .select_from(Booking)
                .where(Booking.status == "pending_confirm")
            )
        ).one()
        or 0
    )
    active_bookings = int(
        (
            await session.exec(
                select(func.count()).select_from(Booking).where(Booking.status == "active")
            )
        ).one()
        or 0
    )
    invoice_pending = int(
        (
            await session.exec(
                select(func.count())
                .select_from(InvoiceRequest)
                .where(InvoiceRequest.status == "requested")
            )
        ).one()
        or 0
    )
    sessions_active = int(
        (
            await session.exec(
                select(func.count())
                .select_from(StaffSession)
                .where(StaffSession.revoked == False, StaffSession.expires_at > now)  # noqa: E712
            )
        ).one()
        or 0
    )
    users_total = int((await session.exec(select(func.count()).select_from(User))).one() or 0)

    store_tiles = []
    online_n = 0
    missing_manager = 0
    for s in stores:
        sid = int(s.id or 0)
        hb = hb_map.get(sid)
        online = bool(hb and hb.ts and now - float(hb.ts) < 120)
        if online:
            online_n += 1
        has_mgr = sid in manager_store_ids
        if s.enabled and not has_mgr:
            missing_manager += 1
        store_tiles.append(
            {
                "id": sid,
                "name": s.name,
                "enabled": bool(s.enabled),
                "online": online,
                "has_manager": has_mgr,
                "hot_persons": int(hb.hot_persons) if hb else 0,
                "heartbeat_at": float(hb.ts) if hb else 0,
                "has_gate": bool(getattr(s, "has_gate", False)),
                "has_inner": bool(getattr(s, "has_inner", False)),
            }
        )

    access = access_ctl.access_status_public()
    out = {
        "ok": True,
        "generated_at": now,
        "summary": {
            "stores": len(stores),
            "stores_enabled": sum(1 for s in stores if s.enabled),
            "online": online_n,
            "managers": len(manager_store_ids),
            "missing_manager": missing_manager,
            "today_bookings": today_bookings,
            "pending_confirm": pending_confirm,
            "active_bookings": active_bookings,
            "invoice_pending": invoice_pending,
            "sessions_active": sessions_active,
            "users": users_total,
        },
        "stores": store_tiles,
        "access": access,
        "alerts": [
            *(
                [{"level": "warn", "code": "missing_manager", "text": f"{missing_manager} 家门店未配店长"}]
                if missing_manager
                else []
            ),
            *(
                [{"level": "warn", "code": "offline", "text": f"{len(stores) - online_n} 家现场离线"}]
                if stores and online_n < len(stores)
                else []
            ),
            *(
                [{"level": "info", "code": "invoice", "text": f"{invoice_pending} 张发票待开"}]
                if invoice_pending
                else []
            ),
            *(
                [{"level": "info", "code": "pending_confirm", "text": f"{pending_confirm} 笔预约待确认"}]
                if pending_confirm
                else []
            ),
        ],
    }
    cache.set("admin:platform-dashboard", out, 8.0)
    return out


@router.get("/ops/health")
async def ops_health(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.config import settings

    staff.require_platform_console()
    db_path = settings.data_path() / "classroom.sqlite3"
    staging = settings.data_path() / "face_staging"
    staging_count = _count_dir_files(staging)
    now = time.time()
    hb_rows = await session.exec(select(CenterHeartbeat).limit(200))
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
    staff.require_platform_console()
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
    from app.services.rate_limit import limit_staff_write
    from app.services.ttl_cache import cache

    staff.require_platform_console()
    limit_staff_write(staff.actor)
    cache.set("ops:maintenance_requested", True, 300)
    return {"ok": True, "message": "已安排"}


@router.post("/ops/backup")
async def ops_backup(staff: StaffPrincipal = Depends(current_staff)):
    """手动备份 SQLite（sqlite .backup 语义的文件拷贝）。"""
    import shutil
    from datetime import datetime, timezone
    from pathlib import Path

    from app.config import settings

    staff.require_platform_console()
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
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    """传感器告警收件箱：只展示，不发继电器。"""
    rows = await alert_svc.list_alerts(session, state=state, limit=limit)
    return {"items": [alert_svc.public_dict(r) for r in rows]}


@router.post("/alerts/{alert_id}/ack")
async def admin_alert_ack(
    alert_id: str,
    body: AlertAckBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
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
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.models import TeacherStoreBind

    sid = staff.active_store_id
    if sid:
        binds = (
            await session.exec(select(TeacherStoreBind).where(TeacherStoreBind.store_id == int(sid)))
        ).all()
        ids = [b.teacher_id for b in binds]
        from sqlmodel import col

        rows = (
            (
                await session.exec(
                    select(Teacher).where(col(Teacher.id).in_(ids)).order_by(Teacher.id)
                )
            ).all()
            if ids
            else []
        )
    else:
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
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.services import teacher_bind as tb

    sid = staff.active_store_id
    if not sid:
        raise HTTPException(400, "请先进入门店")
    phone = (body.phone or "").strip()
    if phone:
        if not staff.is_store_manager() and not staff.legacy:
            raise HTTPException(403, "仅店长可绑定教师")
        t = await tb.bind_phone_to_store(
            session, phone=phone, store_id=int(sid), name=body.name or ""
        )
        if body.title:
            t.title = body.title.strip()
        if body.bio:
            t.bio = body.bio.strip()
        session.add(t)
        await session.commit()
        await session.refresh(t)
        await _log(
            session, staff.actor, "teacher_bind", detail=t.phone, ref_type="teacher", ref_id=str(t.id)
        )
        return _teacher_admin_dict(t)
    kind = body.kind if body.kind in ("resident", "guest") else "resident"
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(400, "请填写手机号或姓名")
    t = Teacher(
        name=name,
        title=body.title.strip(),
        avatar_url=body.avatar_url.strip(),
        kind=kind,
        bio=body.bio.strip(),
        featured=body.featured,
        enabled=body.enabled,
        school_id=int(sid),
        status="active",
    )
    session.add(t)
    await session.flush()
    from app.models import TeacherStoreBind

    session.add(TeacherStoreBind(teacher_id=int(t.id or 0), store_id=int(sid)))
    await session.commit()
    await session.refresh(t)
    await _log(session, staff.actor, "teacher_create", detail=t.name, ref_type="teacher", ref_id=str(t.id))
    return _teacher_admin_dict(t)


@router.delete("/teachers/{teacher_id}/bind")
async def admin_unbind_teacher(
    teacher_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    from app.services import teacher_bind as tb

    if not staff.is_store_manager() and not staff.legacy:
        raise HTTPException(403, "仅店长可解绑教师")
    sid = staff.active_store_id
    if not sid:
        raise HTTPException(400, "请先进入门店")
    await tb.unbind_store(session, teacher_id=teacher_id, store_id=int(sid))
    await _log(session, staff.actor, "teacher_unbind", ref_type="teacher", ref_id=str(teacher_id))
    return {"ok": True}


@router.patch("/teachers/{teacher_id}")
async def admin_patch_teacher(
    teacher_id: int,
    body: TeacherUpdateBody,
    session: AsyncSession = Depends(get_session),
    staff: str = Depends(store_ops_staff),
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
    staff: str = Depends(store_ops_staff),
):
    row = await teachers_svc.set_presence(session, teacher_id, body.on_site)
    t = await session.get(Teacher, teacher_id)
    await _log(
        session,
        staff.actor,
        "teacher_presence",
        detail="on" if body.on_site else "off",
        ref_type="teacher",
        ref_id=str(teacher_id),
    )
    return _teacher_admin_dict(t, row)  # type: ignore[arg-type]


@router.get("/teacher-shifts")
async def admin_list_shifts(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
    from_ts: float | None = Query(default=None),
    to_ts: float | None = Query(default=None),
    teacher_id: int | None = Query(default=None),
):
    now = time.time()
    start = from_ts if from_ts is not None else now - 86400
    end = to_ts if to_ts is not None else now + 14 * 86400
    room_id = await _active_room_id(session, staff)
    filters = [TeacherShift.start_ts < end, TeacherShift.end_ts > start]
    if room_id is not None:
        filters.append(TeacherShift.room_id == room_id)
    if teacher_id is not None:
        filters.append(TeacherShift.teacher_id == teacher_id)
    from sqlalchemy import and_ as _and

    rows = list(
        (
            await session.exec(
                select(TeacherShift).where(_and(*filters)).order_by(TeacherShift.start_ts)
            )
        ).all()
    )
    teachers = {
        t.id: t for t in (await session.exec(select(Teacher))).all() if t.id is not None
    }
    occ = await teachers_svc.occupancy_by_shifts(session, rows)
    items = []
    for s in rows:
        t = teachers.get(s.teacher_id)
        booked = occ.get(int(s.id or 0), 0)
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
    staff: str = Depends(store_ops_staff),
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


@router.patch("/teacher-shifts/{shift_id}")
async def admin_patch_shift(
    shift_id: int,
    body: TeacherShiftPatchBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(store_ops_staff),
):
    row = await session.get(TeacherShift, shift_id)
    if row is None:
        raise HTTPException(404, "排班不存在")
    row.capacity = body.capacity
    await session.commit()
    await session.refresh(row)
    await _log(session, staff.actor, "shift_update", ref_type="shift", ref_id=str(shift_id))
    return {
        "id": row.id,
        "teacher_id": row.teacher_id,
        "room_id": row.room_id,
        "start_ts": row.start_ts,
        "end_ts": row.end_ts,
        "capacity": row.capacity,
    }


@router.delete("/teacher-shifts/{shift_id}")
async def admin_delete_shift(
    shift_id: int,
    session: AsyncSession = Depends(get_session),
    staff: str = Depends(store_ops_staff),
):
    s = await session.get(TeacherShift, shift_id)
    if s is None:
        raise HTTPException(404, "排班不存在")
    await session.delete(s)
    await session.commit()
    await _log(session, staff.actor, "shift_delete", ref_type="shift", ref_id=str(shift_id))
    return {"ok": True}


class PrivateNoteBody(BaseModel):
    body: str = Field(default="", max_length=2000)


@router.get("/private-notes/{subject_type}/{subject_id}")
async def get_private_note(
    subject_type: str,
    subject_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import private_notes as notes_svc

    if subject_type not in notes_svc.SUBJECTS:
        raise HTTPException(400, "无效对象类型")
    row = await notes_svc.get_note(session, staff, subject_type, subject_id)
    return {"body": (row.body if row else ""), "updated_at": (row.updated_at if row else 0)}


@router.put("/private-notes/{subject_type}/{subject_id}")
async def put_private_note(
    subject_type: str,
    subject_id: int,
    body: PrivateNoteBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import private_notes as notes_svc

    if subject_type not in notes_svc.SUBJECTS:
        raise HTTPException(400, "无效对象类型")
    row = await notes_svc.upsert_note(session, staff, subject_type, subject_id, body.body)
    return {"body": row.body, "updated_at": row.updated_at}


@router.post("/private-notes/{subject_type}/flags")
async def flag_private_notes(
    subject_type: str,
    body: dict,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import private_notes as notes_svc

    ids = body.get("ids") or []
    if not isinstance(ids, list):
        ids = []
    flagged = await notes_svc.flagged_ids(session, staff, subject_type, [int(x) for x in ids[:200]])
    return {"ids": sorted(flagged)}


class PersonalTagBody(BaseModel):
    label: str = Field(default="", max_length=24)
    color: str = Field(default="#1a6b5c", max_length=16)


class PersonalTagPatchBody(BaseModel):
    label: str | None = Field(default=None, max_length=24)
    color: str | None = Field(default=None, max_length=16)


class PersonalTagLinksBody(BaseModel):
    tag_ids: list[int] = Field(default_factory=list)


@router.get("/personal-tags")
async def list_personal_tags(
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import personal_tags as tags_svc

    return {"items": await tags_svc.list_tags(session, staff)}


@router.post("/personal-tags")
async def create_personal_tag(
    body: PersonalTagBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import personal_tags as tags_svc

    return await tags_svc.create_tag(session, staff, label=body.label, color=body.color)


@router.patch("/personal-tags/{tag_id}")
async def patch_personal_tag(
    tag_id: int,
    body: PersonalTagPatchBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import personal_tags as tags_svc

    return await tags_svc.update_tag(
        session, staff, tag_id, label=body.label, color=body.color
    )


@router.delete("/personal-tags/{tag_id}")
async def delete_personal_tag(
    tag_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import personal_tags as tags_svc

    await tags_svc.delete_tag(session, staff, tag_id)
    return {"ok": True}


@router.get("/personal-tags/links/{subject_type}/{subject_id}")
async def get_personal_tag_links(
    subject_type: str,
    subject_id: int,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import personal_tags as tags_svc

    return {"items": await tags_svc.links_for_subject(session, staff, subject_type, subject_id)}


@router.put("/personal-tags/links/{subject_type}/{subject_id}")
async def put_personal_tag_links(
    subject_type: str,
    subject_id: int,
    body: PersonalTagLinksBody,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import personal_tags as tags_svc

    items = await tags_svc.set_links(session, staff, subject_type, subject_id, body.tag_ids)
    return {"items": items}


@router.post("/personal-tags/links/{subject_type}/batch")
async def batch_personal_tag_links(
    subject_type: str,
    body: dict,
    session: AsyncSession = Depends(get_session),
    staff: StaffPrincipal = Depends(current_staff),
):
    from app.services import personal_tags as tags_svc

    ids = body.get("ids") or []
    if not isinstance(ids, list):
        ids = []
    mapping = await tags_svc.batch_links(session, staff, subject_type, [int(x) for x in ids[:200]])
    return {"map": {str(k): v for k, v in mapping.items()}}
