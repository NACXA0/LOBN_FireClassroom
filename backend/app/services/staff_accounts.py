from __future__ import annotations

import time
import uuid

from fastapi import HTTPException, Request
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import StaffAccount, StaffLoginTicket, StaffStoreRole, Store
from app.security.staff_auth import (
    ROLE_MANAGER,
    ROLE_OPS,
    is_admin_phone,
    load_principal_for_account,
    normalize_phone,
    register_staff_session,
    token_for_principal,
)


def account_public(account: StaffAccount, roles: list[StaffStoreRole] | None = None) -> dict:
    return {
        "id": account.id,
        "phone": account.phone,
        "openid_bound": bool(account.openid),
        "openid": (account.openid or "")[:8] + "…" if account.openid else "",
        "is_admin": is_admin_phone(account.phone),
        "roles": [
            {"id": r.id, "store_id": r.store_id, "role": r.role}
            for r in (roles or [])
        ],
        "created_at": account.created_at,
        "updated_at": account.updated_at,
    }


async def list_accounts(session: AsyncSession) -> list[dict]:
    rows = await session.exec(select(StaffAccount).order_by(StaffAccount.id).limit(2000))
    accounts = list(rows.all())
    if not accounts:
        return []
    ids = [int(a.id) for a in accounts if a.id is not None]
    from sqlmodel import col

    all_roles = list(
        (
            await session.exec(
                select(StaffStoreRole).where(col(StaffStoreRole.account_id).in_(ids)).limit(5000)
            )
        ).all()
    )
    by_account: dict[int, list[StaffStoreRole]] = {}
    for r in all_roles:
        by_account.setdefault(int(r.account_id), []).append(r)
    return [account_public(acc, by_account.get(int(acc.id or 0), [])) for acc in accounts]


async def upsert_account_with_role(
    session: AsyncSession,
    *,
    phone: str,
    store_id: int,
    role: str,
) -> StaffAccount:
    phone_n = normalize_phone(phone)
    if len(phone_n) < 11:
        raise HTTPException(400, "手机号无效")
    if role not in (ROLE_MANAGER, ROLE_OPS):
        raise HTTPException(400, "角色仅支持 manager 或 ops")
    store = await session.get(Store, store_id)
    if store is None:
        raise HTTPException(404, "门店不存在")
    if is_admin_phone(phone_n):
        raise HTTPException(400, "该手机号已是配置中的管理员，无需再绑店角色")

    rows = await session.exec(select(StaffAccount).where(StaffAccount.phone == phone_n))
    account = rows.first()
    if account is None:
        account = StaffAccount(phone=phone_n, openid=None)
        session.add(account)
        await session.flush()

    # 一店一店长：任命店长时清掉该店其他店长角色
    if role == ROLE_MANAGER:
        other_managers = list(
            (
                await session.exec(
                    select(StaffStoreRole).where(
                        StaffStoreRole.store_id == store_id,
                        StaffStoreRole.role == ROLE_MANAGER,
                    )
                )
            ).all()
        )
        for om in other_managers:
            if om.account_id != account.id:
                await session.delete(om)

    existing = await session.exec(
        select(StaffStoreRole).where(
            StaffStoreRole.account_id == account.id,
            StaffStoreRole.store_id == store_id,
        )
    )
    row = existing.first()
    if row:
        row.role = role
    else:
        # 同一人在同一店只能有一个身份（店长或运维）
        session.add(StaffStoreRole(account_id=account.id or 0, store_id=store_id, role=role))
    account.updated_at = time.time()
    await session.commit()
    await session.refresh(account)
    return account


async def delete_store_role(session: AsyncSession, role_id: int) -> None:
    row = await session.get(StaffStoreRole, role_id)
    if row is None:
        raise HTTPException(404, "角色不存在")
    account_id = row.account_id
    await session.delete(row)
    await session.commit()
    # 若账号无角色且非管理员，保留账号以便再次授权
    _ = account_id


async def delete_account(session: AsyncSession, account_id: int) -> None:
    account = await session.get(StaffAccount, account_id)
    if account is None:
        raise HTTPException(404, "账号不存在")
    roles = await session.exec(select(StaffStoreRole).where(StaffStoreRole.account_id == account_id))
    for r in roles.all():
        await session.delete(r)
    await session.delete(account)
    await session.commit()


async def bind_openid_and_login(
    session: AsyncSession,
    *,
    openid: str,
    phone: str | None = None,
    request: Request | None = None,
) -> tuple[str, dict]:
    """已绑定 openid → 直接登录；首次须 phone 匹配/登记账号并写入手机号与 openid。"""
    if not openid:
        raise HTTPException(400, "缺少 openid")

    async def _issue(principal):
        if request is not None:
            return await register_staff_session(session, principal, request=request)
        return token_for_principal(principal)

    rows = await session.exec(select(StaffAccount).where(StaffAccount.openid == openid))
    account = rows.first()
    if account is not None:
        # 再次登录只认微信 openid；手机号仅首次登记
        principal = await load_principal_for_account(session, account)
        token = await _issue(principal)
        return token, {
            "need_phone": False,
            "actor": principal.actor,
            "is_admin": principal.is_admin,
            "store_ids": principal.store_ids,
            "store_roles": principal.store_roles,
            "phone": principal.phone,
        }

    if not phone:
        return "", {"need_phone": True, "message": "首次登录请授权手机号"}

    phone_n = normalize_phone(phone)
    rows = await session.exec(select(StaffAccount).where(StaffAccount.phone == phone_n))
    account = rows.first()
    if account is None:
        if not is_admin_phone(phone_n):
            raise HTTPException(403, "手机号未授权，请联系管理员录入")
        account = StaffAccount(phone=phone_n, openid=openid)
        session.add(account)
    else:
        if account.openid and account.openid != openid:
            raise HTTPException(403, "该手机号已绑定其他微信")
        account.openid = openid
        account.updated_at = time.time()

    await session.commit()
    await session.refresh(account)

    if is_admin_phone(phone_n):
        from app.security.staff_auth import StaffPrincipal, ROLE_ADMIN

        principal = StaffPrincipal(
            kind=ROLE_ADMIN,
            phone=phone_n,
            openid=openid,
            account_id=account.id,
            is_admin=True,
            store_ids=[],
            store_roles={},
        )
    else:
        principal = await load_principal_for_account(session, account)

    token = await _issue(principal)
    return token, {
        "need_phone": False,
        "actor": principal.actor,
        "is_admin": principal.is_admin,
        "store_ids": principal.store_ids,
        "store_roles": principal.store_roles,
        "phone": principal.phone,
    }


async def create_login_ticket(session: AsyncSession) -> StaffLoginTicket:
    now = time.time()
    ticket = StaffLoginTicket(
        id=uuid.uuid4().hex,
        status="pending",
        created_at=now,
        expires_at=now + 300,
    )
    session.add(ticket)
    await session.commit()
    await session.refresh(ticket)
    return ticket


async def complete_login_ticket(session: AsyncSession, ticket_id: str, access_token: str, actor: str) -> None:
    row = await session.get(StaffLoginTicket, ticket_id)
    if row is None or row.status != "pending" or row.expires_at < time.time():
        raise HTTPException(400, "登录码无效或已过期")
    row.status = "done"
    row.access_token = access_token
    row.actor = actor
    await session.commit()


async def poll_login_ticket(session: AsyncSession, ticket_id: str) -> dict:
    row = await session.get(StaffLoginTicket, ticket_id)
    if row is None:
        raise HTTPException(404, "登录码不存在")
    if row.expires_at < time.time() and row.status == "pending":
        row.status = "expired"
        await session.commit()
    return {
        "ticket_id": row.id,
        "status": row.status,
        "access_token": row.access_token if row.status == "done" else "",
        "actor": row.actor if row.status == "done" else "",
        "expires_at": row.expires_at,
    }
