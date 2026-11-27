from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from dataclasses import dataclass, field

import jwt
from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import StaffAccount, StaffSession, StaffStoreRole
from app.services import access_control as access_ctl

_bearer = HTTPBearer(auto_error=False)
_SALT = b"lobn-staff-v1"
_ROUNDS = 120000

ROLE_ADMIN = "admin"
ROLE_MANAGER = "manager"
ROLE_OPS = "ops"
ROLE_TEACHER = "teacher"


def hash_staff_password(password: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), _SALT, _ROUNDS).hex()


def verify_staff_password(password: str) -> bool:
    expected = settings.staff_password_hash.encode()
    got = hash_staff_password(password).encode()
    return hmac.compare_digest(expected, got)


def normalize_phone(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if digits.startswith("86") and len(digits) == 13:
        digits = digits[2:]
    return digits


def is_admin_phone(phone: str) -> bool:
    p = normalize_phone(phone)
    if p in {normalize_phone(x) for x in (settings.admin_phones or []) if x}:
        return True
    # 开发示例：全集身份号 / 旧管理员号
    if not settings.is_prod and p in ("13000000001", "13800000001"):
        return True
    return False


def mask_phone(phone: str) -> str:
    p = normalize_phone(phone)
    if len(p) >= 7:
        return f"{p[:3]}****{p[-4:]}"
    return p or ""


def role_label_zh(role: str | None, *, platform: bool = False, legacy: bool = False) -> str:
    if legacy:
        return "本地管理员"
    if platform or role == ROLE_ADMIN:
        return "管理员"
    if role == ROLE_MANAGER:
        return "店长"
    if role == ROLE_OPS:
        return "运维"
    if role == ROLE_TEACHER:
        return "教师"
    return "店员"


def format_staff_display(
    *,
    phone: str = "",
    role: str | None = None,
    legacy: bool = False,
    is_admin: bool = False,
    is_teacher: bool = False,
    platform: bool = False,
) -> str:
    if legacy:
        return "本地管理员"
    r = role
    if is_admin or platform:
        r = ROLE_ADMIN
    elif is_teacher and r not in (ROLE_MANAGER, ROLE_OPS, ROLE_ADMIN):
        r = ROLE_TEACHER
    label = role_label_zh(r, platform=platform or is_admin, legacy=False)
    masked = mask_phone(phone)
    return f"{label} · {masked}" if masked else label


def format_actor_display(actor: str) -> str:
    """把审计 actor 键转成中文展示。"""
    raw = (actor or "").strip()
    if not raw:
        return "未知"
    if raw.startswith("legacy:"):
        return "本地管理员"
    parts = raw.split(":")
    who = parts[0] if parts else ""
    role = parts[1] if len(parts) > 1 else ""
    return format_staff_display(
        phone=who if who.isdigit() else "",
        role=role,
        is_admin=role == ROLE_ADMIN,
        is_teacher=role == ROLE_TEACHER,
        platform=role == ROLE_ADMIN and "store=*" in raw,
    )


@dataclass
class StaffPrincipal:
    """店员身份：管理员全站 / 店长运维按店 / 教师控制台。"""

    kind: str = ROLE_ADMIN
    phone: str = ""
    openid: str = ""
    account_id: int | None = None
    store_ids: list[int] = field(default_factory=list)
    store_roles: dict[int, str] = field(default_factory=dict)
    active_store_id: int | None = None
    is_admin: bool = False
    # 口令登录或非生产默认身份：保持旧测试与本地开发可用
    legacy: bool = False
    session_jti: str | None = None
    teacher_id: int | None = None
    is_teacher: bool = False
    # 请求级：teacher | platform | None（一人多身份时选择控制台）
    prefer_console: str | None = None

    @property
    def in_platform_console(self) -> bool:
        """平台管理员端：无当前门店。切到某店或教师台后离开。"""
        if self.prefer_console == "teacher" and self.is_teacher and self.teacher_id:
            return False
        if self.legacy:
            return self.active_store_id is None
        return bool(self.is_admin) and self.active_store_id is None

    @property
    def in_teacher_console(self) -> bool:
        """教师控制台：有 teacher_id，且未切入门店端；管理员可用 prefer_console=teacher 进入。"""
        if not self.is_teacher or not self.teacher_id:
            return False
        if self.active_store_id is not None:
            return False
        if self.prefer_console == "teacher":
            return True
        if self.is_admin or self.legacy:
            return False
        if self.store_roles:
            return False
        return True

    def require_teacher(self) -> None:
        if self.is_teacher and self.teacher_id:
            return
        raise HTTPException(403, "需要教师身份")

    def acting_store_role(self, store_id: int | None = None) -> str | None:
        """当前（或指定）店的门店身份。管理员切入某店时临席店长。"""
        sid = int(store_id) if store_id is not None else self.active_store_id
        if sid is None:
            return None
        granted = self.store_roles.get(int(sid))
        if granted in (ROLE_MANAGER, ROLE_OPS):
            return granted
        if self.legacy or self.is_admin:
            return ROLE_MANAGER
        return None

    @property
    def actor(self) -> str:
        """审计用技术键；界面请用 display_label。"""
        who = self.phone or self.openid or ("legacy:" + settings.staff_username)
        if self.in_platform_console:
            return f"{who}:{ROLE_ADMIN}:store=*"
        sid_n = self.active_store_id
        role = self.acting_store_role(sid_n) or self.kind
        sid = str(sid_n) if sid_n is not None else "-"
        return f"{who}:{role}:store={sid}"

    @property
    def display_label(self) -> str:
        """给人看的身份文案（中文）。"""
        return format_staff_display(
            phone=self.phone,
            role=self.acting_store_role() or self.kind,
            legacy=self.legacy,
            is_admin=self.is_admin,
            is_teacher=self.is_teacher,
            platform=self.in_platform_console,
        )

    def role_for(self, store_id: int | None) -> str | None:
        if store_id is None:
            return ROLE_ADMIN if self.in_platform_console else None
        return self.acting_store_role(int(store_id))

    def can_access_store(self, store_id: int) -> bool:
        if self.legacy or self.is_admin:
            return True
        return int(store_id) in self.store_ids

    def can_mutate_store(self, store_id: int) -> bool:
        """门店端可改本店业务；平台端管理员不改单店。"""
        if self.legacy:
            return True
        if self.is_admin:
            return self.active_store_id is not None and int(store_id) == int(self.active_store_id)
        return int(store_id) in self.store_ids

    def can_edit_price(self, store_id: int | None = None) -> bool:
        """店长（含管理员临席店长）可改本店定价。"""
        if self.legacy:
            return True
        sid = int(store_id) if store_id is not None else self.active_store_id
        if sid is None:
            return False
        return self.acting_store_role(sid) == ROLE_MANAGER

    def is_store_manager(self, store_id: int | None = None) -> bool:
        """当前（或指定）门店是否为店长。"""
        if self.legacy:
            return True
        sid = int(store_id) if store_id is not None else self.active_store_id
        if sid is None:
            return ROLE_MANAGER in self.store_roles.values()
        return self.acting_store_role(sid) == ROLE_MANAGER

    def managed_store_ids(self) -> list[int]:
        """店长可管辖的门店 id。"""
        if self.legacy:
            return list(self.store_ids) if self.store_ids else []
        if self.is_admin and self.active_store_id is not None:
            return [int(self.active_store_id)]
        return [sid for sid, role in self.store_roles.items() if role == ROLE_MANAGER]

    def can_manage_staff_for(self, store_id: int) -> bool:
        """平台端管理员可管店长；门店端店长可管本店运维。"""
        if self.legacy:
            return True
        if self.in_platform_console:
            return True
        return self.acting_store_role(int(store_id)) == ROLE_MANAGER

    def can_store_ops(self) -> bool:
        """是否在门店端（预约/学员/商品等）。平台端（无当前店）不可。"""
        if self.legacy or self.is_admin:
            return self.active_store_id is not None
        return bool(self.store_ids)

    def can_assign_manager(self) -> bool:
        """仅平台端可配置店长。"""
        if self.legacy:
            return self.in_platform_console
        return self.in_platform_console

    def can_assign_ops(self) -> bool:
        """门店端店长（含管理员临席）可配运维。"""
        if self.legacy:
            return True
        if self.is_admin:
            return self.active_store_id is not None
        return bool(self.managed_store_ids())

    def require_admin(self) -> None:
        if self.legacy or self.is_admin:
            return
        raise HTTPException(403, "需要管理员")

    def require_platform_console(self) -> None:
        """平台端接口：门店开通、系统设置等。"""
        if self.legacy and self.active_store_id is None:
            return
        if self.in_platform_console:
            return
        if self.is_admin and self.active_store_id is not None:
            raise HTTPException(403, "当前在门店端，请先回到平台管理员")
        raise HTTPException(403, "需要平台管理员")

    def require_store_ops(self) -> None:
        """单店运营接口：需已进入门店端。"""
        if self.can_store_ops():
            return
        if self.is_admin:
            raise HTTPException(403, "请先从侧栏进入具体门店")
        raise HTTPException(403, "需要店长或运维身份")

    def require_staff_manage(self, store_id: int | None = None) -> None:
        if self.legacy or self.in_platform_console:
            return
        if store_id is not None and self.can_manage_staff_for(store_id):
            return
        if store_id is None and self.managed_store_ids():
            return
        raise HTTPException(403, "需要管理员或店长")

    def require_store_mutate(self, store_id: int) -> None:
        if self.can_mutate_store(store_id):
            return
        if self.is_admin and self.active_store_id is None:
            raise HTTPException(403, "请先从侧栏进入具体门店")
        raise HTTPException(403, "无权操作该门店")

    def require_price_edit(self, store_id: int | None = None) -> None:
        if self.can_edit_price(store_id):
            return
        raise HTTPException(403, "仅店长可改价")

    def filter_store_ids(self, requested: int | None = None) -> list[int] | None:
        """None = 不限制（管理员/legacy 始终全部门店）；店员返回可访问列表。

        注意：as_store_id 只表示「当前工作店」上下文，不能把管理员的门店列表裁成单店。
        """
        if self.legacy or self.is_admin:
            return None
        ids = list(self.store_ids)
        if requested is not None:
            rid = int(requested)
            if rid not in ids:
                raise HTTPException(403, "无权访问该门店")
            return [rid]
        return ids


def create_staff_token(
    *,
    sub: str,
    is_admin: bool = False,
    account_id: int | None = None,
    store_roles: dict[int, str] | None = None,
    active_store_id: int | None = None,
    phone: str = "",
    openid: str = "",
    legacy: bool = False,
    teacher_id: int | None = None,
    is_teacher: bool = False,
    jti: str | None = None,
    ttl_sec: int = 8 * 3600,
) -> str:
    now = int(time.time())
    roles = [[int(sid), role] for sid, role in (store_roles or {}).items()]
    payload = {
        "sub": sub,
        "iat": now,
        "exp": now + ttl_sec,
        "typ": "staff",
        "jti": jti or uuid.uuid4().hex,
        "adm": bool(is_admin),
        "aid": account_id,
        "roles": roles,
        "sid": active_store_id,
        "phone": phone or "",
        "openid": openid or "",
        "legacy": bool(legacy),
        "tid": teacher_id,
        "tch": bool(is_teacher),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


async def register_staff_session(
    session: AsyncSession,
    principal: StaffPrincipal,
    *,
    request: Request | None = None,
    ttl_sec: int = 8 * 3600,
) -> str:
    """签发带 jti 的令牌并登记可撤销会话。"""
    access_ctl.assert_staff_access(principal)
    jti = uuid.uuid4().hex
    now = time.time()
    ua = ""
    ip = ""
    if request is not None:
        ua = (request.headers.get("user-agent") or "")[:240]
        ip = (request.client.host if request.client else "")[:64]
    row = StaffSession(
        jti=jti,
        account_id=principal.account_id,
        actor=principal.actor,
        role_key=access_ctl.role_key_for_principal(principal),
        created_at=now,
        expires_at=now + ttl_sec,
        revoked=False,
        user_agent=ua,
        ip=ip,
        last_seen_at=now,
    )
    session.add(row)
    await session.commit()
    return create_staff_token(
        sub=principal.phone or principal.openid or settings.staff_username,
        is_admin=principal.is_admin,
        account_id=principal.account_id,
        store_roles=principal.store_roles,
        active_store_id=principal.active_store_id,
        phone=principal.phone,
        openid=principal.openid,
        legacy=principal.legacy,
        teacher_id=principal.teacher_id,
        is_teacher=principal.is_teacher,
        jti=jti,
        ttl_sec=ttl_sec,
    )


def principal_from_claims(data: dict) -> StaffPrincipal:
    roles_raw = data.get("roles") or []
    store_roles: dict[int, str] = {}
    for item in roles_raw:
        try:
            sid, role = int(item[0]), str(item[1])
            if role in (ROLE_MANAGER, ROLE_OPS):
                store_roles[sid] = role
        except (TypeError, ValueError, IndexError):
            continue
    is_admin = bool(data.get("adm"))
    legacy = bool(data.get("legacy"))
    is_teacher = bool(data.get("tch"))
    tid = data.get("tid")
    teacher_id = int(tid) if tid is not None else None
    active = data.get("sid")
    if active is not None:
        active_store_id = int(active)
    elif is_admin or legacy:
        # 管理员默认平台端；门店角色仅在 as_store_id 切入时生效
        active_store_id = None
    elif store_roles:
        active_store_id = next(iter(store_roles), None)
    else:
        active_store_id = None
    if is_admin:
        kind = ROLE_ADMIN
    elif active_store_id is not None and store_roles.get(active_store_id):
        kind = store_roles[active_store_id]
    elif is_teacher:
        kind = ROLE_TEACHER
    else:
        kind = store_roles.get(active_store_id or -1) or ROLE_OPS
    jti = data.get("jti")
    return StaffPrincipal(
        kind=kind,
        phone=str(data.get("phone") or ""),
        openid=str(data.get("openid") or ""),
        account_id=int(data["aid"]) if data.get("aid") is not None else None,
        store_ids=sorted(store_roles.keys()),
        store_roles=store_roles,
        active_store_id=active_store_id,
        is_admin=is_admin,
        legacy=legacy,
        session_jti=str(jti) if jti else None,
        teacher_id=teacher_id,
        is_teacher=is_teacher,
    )


def legacy_admin_principal() -> StaffPrincipal:
    return StaffPrincipal(
        kind=ROLE_ADMIN,
        phone="",
        openid="",
        is_admin=True,
        legacy=True,
        active_store_id=None,
    )


async def load_principal_for_account(session: AsyncSession, account: StaffAccount) -> StaffPrincipal:
    from app.models import Teacher

    rows = await session.exec(select(StaffStoreRole).where(StaffStoreRole.account_id == account.id))
    store_roles = {int(r.store_id): r.role for r in rows.all() if r.role in (ROLE_MANAGER, ROLE_OPS)}
    phone = normalize_phone(account.phone)
    admin = is_admin_phone(phone)
    teacher = (
        await session.exec(select(Teacher).where(Teacher.phone == phone, Teacher.enabled == True))  # noqa: E712
    ).first()
    is_teacher = bool(teacher and teacher.status in ("invited", "active"))
    if not admin and not store_roles and not is_teacher:
        raise HTTPException(403, "账号未分配门店角色")
    # 管理员默认平台端（无 active 店）；店长/运维落在首店；纯教师无店
    if admin:
        kind = ROLE_ADMIN
        active = None
    elif store_roles:
        active = next(iter(store_roles), None)
        kind = store_roles[active] if active is not None else ROLE_OPS
    else:
        kind = ROLE_TEACHER
        active = None
    return StaffPrincipal(
        kind=kind,
        phone=phone,
        openid=account.openid or "",
        account_id=account.id,
        store_ids=sorted(store_roles.keys()),
        store_roles=store_roles,
        active_store_id=active,
        is_admin=admin,
        legacy=False,
        teacher_id=int(teacher.id) if teacher and teacher.id else None,
        is_teacher=is_teacher,
    )


def token_for_principal(principal: StaffPrincipal) -> str:
    """无会话登记的签发（测试/内部）；登录请用 register_staff_session。"""
    access_ctl.assert_staff_access(principal)
    sub = principal.phone or principal.openid or settings.staff_username
    return create_staff_token(
        sub=sub,
        is_admin=principal.is_admin,
        account_id=principal.account_id,
        store_roles=principal.store_roles,
        active_store_id=principal.active_store_id,
        phone=principal.phone,
        openid=principal.openid,
        legacy=principal.legacy,
        teacher_id=principal.teacher_id,
        is_teacher=principal.is_teacher,
    )


# 内存节流：避免每个请求都写 last_seen
_last_seen_touch: dict[str, float] = {}
_LAST_SEEN_MIN_INTERVAL = 60.0


async def _check_session_jti(session: AsyncSession, jti: str | None) -> None:
    if not jti:
        return
    row = await session.get(StaffSession, jti)
    if row is None:
        # 旧令牌无登记时放行至过期；新登录必有行
        return
    now = time.time()
    if row.revoked or row.expires_at < now:
        raise HTTPException(401, "会话已失效，请重新登录")
    prev = _last_seen_touch.get(jti, 0.0)
    if now - prev < _LAST_SEEN_MIN_INTERVAL:
        return
    _last_seen_touch[jti] = now
    row.last_seen_at = now
    await session.commit()


def _apply_console_scope(
    principal: StaffPrincipal,
    *,
    as_store_id: int | None,
    as_console: str | None,
) -> StaffPrincipal:
    pref = (as_console or "").strip().lower() or None
    if pref in ("teacher", "platform"):
        principal.prefer_console = pref
    if as_store_id is not None:
        if not principal.can_access_store(as_store_id):
            raise HTTPException(403, "无权切换到该门店")
        principal.active_store_id = int(as_store_id)
        principal.prefer_console = None
    return principal


async def current_staff(
    request: Request,
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    as_store_id: int | None = Query(default=None),
    as_console: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> StaffPrincipal:
    """与生产一致：必须持有有效店员令牌；无令牌 / 无效令牌一律拒绝。"""
    access_ctl.assert_console_open()
    if cred is None:
        raise HTTPException(401, "未登录")
    try:
        data = jwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"])
        if data.get("typ") != "staff":
            raise HTTPException(403, "需要店员令牌")
        await _check_session_jti(session, data.get("jti"))
        principal = principal_from_claims(data)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(401, "令牌无效") from exc

    if principal.legacy:
        raise HTTPException(401, "请重新登录")

    _apply_console_scope(principal, as_store_id=as_store_id, as_console=as_console)
    access_ctl.assert_staff_access(principal)
    _ = request
    return principal


async def current_staff_db(
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
) -> StaffPrincipal:
    """可选：需要时刷新库内角色（多数接口用 JWT 声明即可）。"""
    _ = session
    return staff
