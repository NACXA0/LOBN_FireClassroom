"""门店客服与师生对话（同一套 Thread / Message）。"""

from __future__ import annotations

import json
import time

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import ChatMessage, ChatThread, Teacher


async def get_or_create_thread(
    session: AsyncSession, *, kind: str, user_id: int, peer_id: int
) -> ChatThread:
    if kind not in ("store_cs", "teacher"):
        raise HTTPException(400, "会话类型无效")
    row = (
        await session.exec(
            select(ChatThread).where(
                ChatThread.kind == kind,
                ChatThread.user_id == user_id,
                ChatThread.peer_id == peer_id,
            )
        )
    ).first()
    if row:
        return row
    if kind == "teacher":
        t = await session.get(Teacher, peer_id)
        from app.services.teachers import chat_availability

        if not t:
            raise HTTPException(404, "教师不存在")
        open_chat, reason = chat_availability(t)
        if not open_chat:
            raise HTTPException(403, reason or "暂未开放聊天")
    row = ChatThread(kind=kind, user_id=user_id, peer_id=peer_id, last_message_at=time.time())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def post_message(
    session: AsyncSession,
    *,
    thread_id: int,
    sender_role: str,
    sender_id: int,
    body: str,
    meta: dict | None = None,
) -> ChatMessage:
    thread = await session.get(ChatThread, thread_id)
    if not thread:
        raise HTTPException(404, "会话不存在")
    text = (body or "").strip()
    if not text and not meta:
        raise HTTPException(400, "消息为空")
    msg = ChatMessage(
        thread_id=thread_id,
        sender_role=sender_role,
        sender_id=sender_id,
        body=text[:2000],
        meta_json=json.dumps(meta or {}, ensure_ascii=False),
    )
    session.add(msg)
    thread.last_message_at = time.time()
    session.add(thread)
    await session.commit()
    await session.refresh(msg)
    return msg


async def list_messages(
    session: AsyncSession, *, thread_id: int, limit: int = 50
) -> list[ChatMessage]:
    rows = (
        await session.exec(
            select(ChatMessage)
            .where(ChatMessage.thread_id == thread_id)
            .order_by(ChatMessage.id.desc())
            .limit(limit)
        )
    ).all()
    return list(reversed(rows))


def message_dict(m: ChatMessage) -> dict:
    try:
        meta = json.loads(m.meta_json or "{}")
    except Exception:
        meta = {}
    return {
        "id": m.id,
        "thread_id": m.thread_id,
        "sender_role": m.sender_role,
        "sender_id": m.sender_id,
        "body": m.body,
        "meta": meta,
        "created_at": m.created_at,
    }


def thread_dict(t: ChatThread) -> dict:
    return {
        "id": t.id,
        "kind": t.kind,
        "user_id": t.user_id,
        "peer_id": t.peer_id,
        "last_message_at": t.last_message_at,
        "created_at": t.created_at,
    }
