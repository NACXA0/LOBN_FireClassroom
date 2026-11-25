from __future__ import annotations

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import LedgerAccount, LedgerEntry


async def ensure_account(session: AsyncSession, user_id: int) -> LedgerAccount:
    acc = await session.get(LedgerAccount, user_id)
    if acc is None:
        acc = LedgerAccount(user_id=user_id, balance_minutes=0, frozen_minutes=0)
        session.add(acc)
        await session.flush()
    return acc


async def _idempotent(session: AsyncSession, key: str) -> LedgerEntry | None:
    result = await session.exec(select(LedgerEntry).where(LedgerEntry.idempotency_key == key))
    return result.first()


async def purchase(session: AsyncSession, user_id: int, minutes: int, key: str) -> LedgerAccount:
    existing = await _idempotent(session, key)
    if existing:
        return await ensure_account(session, user_id)
    acc = await ensure_account(session, user_id)
    acc.balance_minutes += minutes
    session.add(
        LedgerEntry(
            user_id=user_id,
            delta=minutes,
            kind="purchase",
            ref_type="purchase",
            ref_id=key,
            idempotency_key=key,
        )
    )
    await session.flush()
    return acc


async def grant_minutes(
    session: AsyncSession,
    user_id: int,
    minutes: int,
    key: str,
    note: str = "",
) -> LedgerAccount:
    """店员发放时长（线下收款或补偿），幂等。"""
    existing = await _idempotent(session, key)
    if existing:
        return await ensure_account(session, user_id)
    acc = await ensure_account(session, user_id)
    acc.balance_minutes += minutes
    session.add(
        LedgerEntry(
            user_id=user_id,
            delta=minutes,
            kind="staff_grant",
            ref_type="staff",
            ref_id=note or key,
            idempotency_key=key,
        )
    )
    await session.flush()
    return acc


async def freeze(session: AsyncSession, user_id: int, minutes: int, key: str, ref_type: str, ref_id: str) -> None:
    if await _idempotent(session, key):
        return
    acc = await ensure_account(session, user_id)
    if acc.balance_minutes < minutes:
        raise HTTPException(400, "时长余额不足")
    acc.balance_minutes -= minutes
    acc.frozen_minutes += minutes
    session.add(
        LedgerEntry(
            user_id=user_id,
            delta=-minutes,
            kind="freeze",
            ref_type=ref_type,
            ref_id=ref_id,
            idempotency_key=key,
        )
    )
    await session.flush()


async def deduct_frozen(session: AsyncSession, user_id: int, minutes: int, key: str, ref_id: str) -> None:
    """opened 回执：冻结转已消费，只一次。"""
    if await _idempotent(session, key):
        return
    acc = await ensure_account(session, user_id)
    use = min(minutes, acc.frozen_minutes)
    acc.frozen_minutes -= use
    session.add(
        LedgerEntry(
            user_id=user_id,
            delta=-use,
            kind="deduct",
            ref_type="grant",
            ref_id=ref_id,
            idempotency_key=key,
        )
    )
    await session.flush()


async def release_frozen(session: AsyncSession, user_id: int, minutes: int, key: str, ref_id: str) -> None:
    if await _idempotent(session, key):
        return
    acc = await ensure_account(session, user_id)
    use = min(minutes, acc.frozen_minutes)
    acc.frozen_minutes -= use
    acc.balance_minutes += use
    session.add(
        LedgerEntry(
            user_id=user_id,
            delta=use,
            kind="release",
            ref_type="grant",
            ref_id=ref_id,
            idempotency_key=key,
        )
    )
    await session.flush()
