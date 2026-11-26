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
    # 开发示例管理员（不写入 settings，避免污染 is_prod 测试）
    if not settings.is_prod and p == "13800000001":
        return True
    return False


@dataclass
class StaffPrincipal:
    """店员身份：管理员全站 / 店长运维按店。"""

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

    @property
    def in_platform_console(self) -> bool:
        """平台管理员端：无当前门店。切到某店后进入门店端。"""
        if self.legacy:
            return self.active_store_id is None
        return bool(self.is_admin) and self.active_store_id is None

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
        who = self.phone or self.openid or ("legacy:" + settings.staff_username)
        if self.in_platform_console:
            return f"{who}:{ROLE_ADMIN}:store=*"
        sid_n = self.active_store_id
        role = self.acting_store_role(sid_n) or self.kind
        sid = str(sid_n) if sid_n is not None else "-"
        return f"{who}:{role}:store={sid}"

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
    active = data.get("sid")
    active_store_id = int(active) if active is not None else (next(iter(store_roles), None))
    kind = ROLE_ADMIN if is_admin else (store_roles.get(active_store_id or -1) or ROLE_OPS)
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
    rows = await session.exec(select(StaffStoreRole).where(StaffStoreRole.account_id == account.id))
    store_roles = {int(r.store_id): r.role for r in rows.all() if r.role in (ROLE_MANAGER, ROLE_OPS)}
    phone = normalize_phone(account.phone)
    admin = is_admin_phone(phone)
    if not admin and not store_roles:
        raise HTTPException(403, "账号未分配门店角色")
    active = next(iter(store_roles), None)
    return StaffPrincipal(
        kind=ROLE_ADMIN if admin else store_roles[active],
        phone=phone,
        openid=account.openid or "",
        account_id=account.id,
        store_ids=sorted(store_roles.keys()),
        store_roles=store_roles,
        active_store_id=active,
        is_admin=admin,
        legacy=False,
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


async def current_staff(
    request: Request,
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    as_store_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> StaffPrincipal:
    access_ctl.assert_console_open()

    # 非生产：无令牌时给 legacy 超管，便于本地开发
    if not settings.is_prod:
        if cred is None:
            principal = legacy_admin_principal()
            access_ctl.assert_staff_access(principal)
            return principal
        try:
            data = jwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"])
            if data.get("typ") == "staff":
                await _check_session_jti(session, data.get("jti"))
                principal = principal_from_claims(data)
                if as_store_id is not None and principal.can_access_store(as_store_id):
                    principal.active_store_id = int(as_store_id)
                access_ctl.assert_staff_access(principal)
                return principal
        except HTTPException:
            raise
        except Exception:
            pass
        principal = legacy_admin_principal()
        access_ctl.assert_staff_access(principal)
        return principal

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

    if as_store_id is not None:
        if not principal.can_access_store(as_store_id):
            raise HTTPException(403, "无权切换到该门店")
        principal.active_store_id = int(as_store_id)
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
