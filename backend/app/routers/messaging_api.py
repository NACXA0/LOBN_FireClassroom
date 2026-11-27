"""客服 / 师生对话。"""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import ChatThread, User, VisitPermitLog
from app.security.jwt_auth import current_user
from app.security.staff_auth import StaffPrincipal, current_staff
from app.services import messaging as msg_svc
from app.services.grants import new_grant_id
from app.models import Grant
from app.services import entitlement as entitlement_svc
from app.services import site_settings as settings_svc
from app.services.stores import get_store_room

router = APIRouter(tags=["对话"])


class OpenThreadBody(BaseModel):
    kind: str  # store_cs|teacher
    peer_id: int
    body: str = ""
    slot_start: float | None = None
    slot_end: float | None = None


class PostBody(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


@router.post("/api/chat/threads")
async def open_thread(
    body: OpenThreadBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    thread = await msg_svc.get_or_create_thread(
        session, kind=body.kind, user_id=int(user.id or 0), peer_id=body.peer_id
    )
    meta = None
    text = (body.body or "").strip()
    if body.kind == "store_cs" and body.slot_start and body.slot_end:
        meta = {"type": "slot_inquiry", "start_ts": body.slot_start, "end_ts": body.slot_end}
        if not text:
            text = "想约这个时段到店"
    if text or meta:
        await msg_svc.post_message(
            session,
            thread_id=int(thread.id or 0),
            sender_role="user",
            sender_id=int(user.id or 0),
            body=text or "想约这个时段到店",
            meta=meta,
        )
        thread = await session.get(ChatThread, thread.id)
    return msg_svc.thread_dict(thread)  # type: ignore[arg-type]


@router.get("/api/chat/threads/{thread_id}/messages")
async def user_messages(
    thread_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    thread = await session.get(ChatThread, thread_id)
    if not thread or thread.user_id != user.id:
        raise HTTPException(404, "会话不存在")
    rows = await msg_svc.list_messages(session, thread_id=thread_id)
    return {"items": [msg_svc.message_dict(m) for m in rows]}


@router.post("/api/chat/threads/{thread_id}/messages")
async def user_post(
    thread_id: int,
    body: PostBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    thread = await session.get(ChatThread, thread_id)
    if not thread or thread.user_id != user.id:
        raise HTTPException(404, "会话不存在")
    msg = await msg_svc.post_message(
        session,
        thread_id=thread_id,
        sender_role="user",
        sender_id=int(user.id or 0),
        body=body.body,
    )
    return msg_svc.message_dict(msg)


@router.get("/api/admin/chat/threads")
async def staff_threads(
    kind: str = Query(default="store_cs"),
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    if kind == "teacher":
        staff.require_teacher()
        q = select(ChatThread).where(
            ChatThread.kind == "teacher", ChatThread.peer_id == staff.teacher_id
        )
    else:
        staff.require_store_ops()
        sid = staff.active_store_id
        if not sid:
            raise HTTPException(400, "需要门店")
        q = select(ChatThread).where(ChatThread.kind == "store_cs", ChatThread.peer_id == int(sid))
    rows = (await session.exec(q.order_by(ChatThread.last_message_at.desc()).limit(50))).all()
    return {"items": [msg_svc.thread_dict(t) for t in rows]}


@router.get("/api/admin/chat/threads/{thread_id}/messages")
async def staff_messages(
    thread_id: int,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    thread = await _staff_thread(session, staff, thread_id)
    rows = await msg_svc.list_messages(session, thread_id=thread_id)
    return {"thread": msg_svc.thread_dict(thread), "items": [msg_svc.message_dict(m) for m in rows]}


@router.post("/api/admin/chat/threads/{thread_id}/messages")
async def staff_post(
    thread_id: int,
    body: PostBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    thread = await _staff_thread(session, staff, thread_id)
    role = "teacher" if thread.kind == "teacher" else "staff"
    sid = int(staff.teacher_id or staff.account_id or 0)
    msg = await msg_svc.post_message(
        session, thread_id=thread_id, sender_role=role, sender_id=sid, body=body.body
    )
    return msg_svc.message_dict(msg)


class VisitConfirmBody(BaseModel):
    user_id: int
    free_visit: bool = False
    reason: str = ""
    window_hours: float = 4.0


@router.post("/api/admin/visit-permit")
async def visit_permit(
    body: VisitConfirmBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    """店员确认到店：扣次或免次后写 Grant。"""
    staff.require_store_ops()
    sid = staff.active_store_id
    if not sid:
        raise HTTPException(400, "需要门店")
    if body.free_visit and not (body.reason or "").strip():
        raise HTTPException(400, "免次须写明原因")
    store, room = await get_store_room(session, int(sid))
    ent_id = None
    if not body.free_visit:
        cfg = await settings_svc.get_or_create(session)
        ent, _ = await entitlement_svc.consume_for_booking(
            session, user_id=body.user_id, cfg=cfg, store_id=int(store.id or sid)
        )
        ent_id = ent.id
    now = time.time()
    hours = max(0.5, min(24.0, float(body.window_hours or 4)))
    grant = Grant(
        grant_id=new_grant_id(),
        user_id=body.user_id,
        room_id=int(room.id or 0),
        source="visit_cs",
        window_start=now,
        window_end=now + hours * 3600,
        status="pending",
    )
    session.add(grant)
    session.add(
        VisitPermitLog(
            store_id=int(store.id or sid),
            user_id=body.user_id,
            staff_actor=staff.actor,
            free_visit=bool(body.free_visit),
            reason=(body.reason or "").strip()[:200],
            entitlement_id=ent_id,
            grant_id=grant.grant_id,
            window_start=grant.window_start,
            window_end=grant.window_end,
        )
    )
    await session.commit()
    return {
        "ok": True,
        "grant_id": grant.grant_id,
        "window_start": grant.window_start,
        "window_end": grant.window_end,
    }


async def _staff_thread(
    session: AsyncSession, staff: StaffPrincipal, thread_id: int
) -> ChatThread:
    thread = await session.get(ChatThread, thread_id)
    if not thread:
        raise HTTPException(404, "会话不存在")
    if thread.kind == "teacher":
        staff.require_teacher()
        if thread.peer_id != staff.teacher_id:
            raise HTTPException(403, "无权查看")
    else:
        staff.require_store_ops()
        if thread.peer_id != staff.active_store_id:
            raise HTTPException(403, "无权查看")
    return thread
