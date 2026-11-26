from __future__ import annotations

import secrets
import string

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Coupon, InviteEvent, User
from app.services import marketing as marketing_svc


_ALPHABET = string.ascii_uppercase + string.digits


def _gen_code(n: int = 8) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(n))


async def ensure_invite_code(session: AsyncSession, user: User) -> str:
    if user.invite_code:
        return user.invite_code
    for _ in range(20):
        code = _gen_code()
        clash = (await session.exec(select(User).where(User.invite_code == code))).first()
        if clash is None:
            user.invite_code = code
            session.add(user)
            await session.flush()
            return code
    raise HTTPException(500, "生成邀请码失败")


async def bind_invite_on_register(
    session: AsyncSession, *, invitee: User, invite_code: str | None
) -> InviteEvent | None:
    """新用户注册时绑定邀请人；防自邀、一号一邀。"""
    code = (invite_code or "").strip().upper()
    if not code:
        return None
    await ensure_invite_code(session, invitee)
    if invitee.invite_code and invitee.invite_code.upper() == code:
        return None
    if invitee.invited_by_user_id:
        return None
    inviter = (await session.exec(select(User).where(User.invite_code == code))).first()
    if inviter is None or inviter.id == invitee.id:
        return None
    existing = (
        await session.exec(select(InviteEvent).where(InviteEvent.invitee_user_id == invitee.id))
    ).first()
    if existing:
        return existing
    invitee.invited_by_user_id = inviter.id
    event = InviteEvent(
        inviter_user_id=inviter.id or 0,
        invitee_user_id=invitee.id or 0,
        invite_code=code,
    )
    session.add(event)
    session.add(invitee)
    await session.flush()
    await grant_invite_rewards(session, event)
    return event


async def grant_invite_rewards(session: AsyncSession, event: InviteEvent) -> int:
    campaigns = list(
        (
            await session.exec(
                select(Coupon).where(
                    Coupon.enabled == True,  # noqa: E712
                    Coupon.grant_mode == "invite",
                )
            )
        ).all()
    )
    n = 0
    for c in campaigns:
        if c.product_id and not event.inviter_rewarded:
            try:
                await marketing_svc._fulfill_coupon_product(
                    session,
                    user_id=event.inviter_user_id,
                    coupon=c,
                    idem_suffix=f"invite:inviter:{event.id}:c{c.id}",
                )
                event.inviter_rewarded = True
                n += 1
            except HTTPException:
                pass
        if (
            getattr(c, "invite_reward_invitee", False)
            and (c.invitee_product_id or c.product_id)
            and not event.invitee_rewarded
        ):
            # 临时覆写 product 发被邀请人奖
            pid = c.invitee_product_id or c.product_id
            from app.models import Coupon as C

            tmp = C(
                id=c.id,
                code=c.code,
                title=c.title,
                product_id=pid,
                grant_mode="invite",
                enabled=True,
            )
            try:
                await marketing_svc._fulfill_coupon_product(
                    session,
                    user_id=event.invitee_user_id,
                    coupon=tmp,
                    idem_suffix=f"invite:invitee:{event.id}:c{c.id}",
                )
                event.invitee_rewarded = True
                n += 1
            except HTTPException:
                pass
    session.add(event)
    await session.flush()
    return n
