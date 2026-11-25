from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass, field

import jwt
from fastapi import Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import StaffAccount, StaffStoreRole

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
    return p in {normalize_phone(x) for x in (settings.admin_phones or []) if x}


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

    @property
    def actor(self) -> str:
        who = self.phone or self.openid or ("legacy:" + settings.staff_username)
        if self.is_admin:
            role = ROLE_ADMIN
            sid = "*"
        else:
            sid_n = self.active_store_id
            role = self.store_roles.get(sid_n or -1) or self.kind
            sid = str(sid_n) if sid_n is not None else "-"
        return f"{who}:{role}:store={sid}"

    def role_for(self, store_id: int | None) -> str | None:
        if self.is_admin:
            return ROLE_ADMIN
        if store_id is None:
            return None
        return self.store_roles.get(int(store_id))

    def can_access_store(self, store_id: int) -> bool:
        if self.legacy or self.is_admin:
            return True
        return int(store_id) in self.store_ids

    def can_mutate_store(self, store_id: int) -> bool:
        """店长/运维可改本店业务；平台管理员不做单店预约/定价操作。"""
        if self.legacy:
            return True
        if self.is_admin:
            return False
        return int(store_id) in self.store_ids

    def can_edit_price(self, store_id: int | None = None) -> bool:
        if self.legacy:
            return True
        if self.is_admin:
            return False
        sid = int(store_id) if store_id is not None else (self.active_store_id or 0)
        return self.store_roles.get(sid) == ROLE_MANAGER

    def require_admin(self) -> None:
        if self.legacy or self.is_admin:
            return
        raise HTTPException(403, "需要管理员")

    def require_store_mutate(self, store_id: int) -> None:
        if self.can_mutate_store(store_id):
            return
        if self.is_admin:
            raise HTTPException(403, "管理员不操作单店业务，请使用店长/运维账号")
        raise HTTPException(403, "无权操作该门店")

    def require_price_edit(self, store_id: int | None = None) -> None:
        if self.can_edit_price(store_id):
            return
        raise HTTPException(403, "仅店长可改价")

    def filter_store_ids(self, requested: int | None = None) -> list[int] | None:
        """None = 不限制（管理员/legacy）；否则返回可访问 store_id 列表。"""
        if self.legacy or self.is_admin:
            if requested is not None:
                return [int(requested)]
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
) -> str:
    now = int(time.time())
    roles = [[int(sid), role] for sid, role in (store_roles or {}).items()]
    payload = {
        "sub": sub,
        "iat": now,
        "exp": now + 8 * 3600,
        "typ": "staff",
        "adm": bool(is_admin),
        "aid": account_id,
        "roles": roles,
        "sid": active_store_id,
        "phone": phone or "",
        "openid": openid or "",
        "legacy": bool(legacy),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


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


async def current_staff(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    as_store_id: int | None = Query(default=None),
) -> StaffPrincipal:
    # 非生产：无令牌时给 legacy 超管，便于本地开发
    if not settings.is_prod:
        if cred is None:
            return legacy_admin_principal()
        try:
            data = jwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"])
            if data.get("typ") == "staff":
                principal = principal_from_claims(data)
                if as_store_id is not None and principal.can_access_store(as_store_id):
                    principal.active_store_id = int(as_store_id)
                return principal
        except Exception:
            pass
        return legacy_admin_principal()

    if cred is None:
        raise HTTPException(401, "未登录")
    try:
        data = jwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"])
        if data.get("typ") != "staff":
            raise HTTPException(403, "需要店员令牌")
        principal = principal_from_claims(data)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(401, "令牌无效") from exc

    if as_store_id is not None:
        if not principal.can_access_store(as_store_id):
            raise HTTPException(403, "无权切换到该门店")
        principal.active_store_id = int(as_store_id)
    return principal


async def current_staff_db(
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
) -> StaffPrincipal:
    """可选：需要时刷新库内角色（多数接口用 JWT 声明即可）。"""
    _ = session
    return staff
