from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import User
from app.security.jwt_auth import current_user
from app.services import face_staging

router = APIRouter(prefix="/api/face", tags=["人脸"])
_LOGGER = logging.getLogger(__name__)


def _addon_base() -> str:
    base = (getattr(settings, "smartcenter_base_url", None) or "").rstrip("/")
    if not base:
        raise HTTPException(503, "店内 SmartCenter 未配置（LOBN_SMARTCENTER_BASE_URL）")
    return base


def _relay_headers(user_id: int) -> dict[str, str]:
    token = getattr(settings, "smartcenter_relay_token", None) or settings.hmac_cloud_secret
    return {
        "X-Lobn-Relay-Token": token,
        "X-Lobn-User-Id": str(user_id),
    }


@router.post("/enroll")
async def enroll_legacy_upload(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    file: UploadFile = File(...),
    store_id: int | None = Form(default=None),
):
    """兼容旧单张上传；新客户端请用 /session/* 实时采集。"""
    row = await face_staging.enroll(session, user, file, store_id=store_id)
    return {
        "ok": True,
        "staging_id": row.id,
        "status": row.status,
        "message": "已暂存。推荐改用实时采集会话。云端不长期保存特征。",
        "deprecated": True,
    }


@router.post("/session/start")
async def session_start(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """店主动：云端把会话开到 SmartCenter Add-on，帧只中继不落库。"""
    user.face_status = "pending"
    session.add(user)
    await session.commit()
    url = f"{_addon_base()}/api/enroll/start"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(
                url,
                headers=_relay_headers(user.id or 0),
                json={
                    "user_id": str(user.id),
                    "display_name": user.nickname or "",
                    "channel": "student",
                },
            )
    except httpx.HTTPError as e:
        _LOGGER.exception("smartcenter session start failed")
        raise HTTPException(502, f"无法连接店内采集服务: {e}") from e
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text)
    data = r.json()
    return {
        "ok": True,
        "session_id": data.get("session_id"),
        "needed": data.get("needed"),
        "progress": data.get("progress", 0),
        "message": "请正对摄像头，按提示采集多帧",
    }


@router.post("/session/{session_id}/frame")
async def session_frame(
    session_id: str,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    file: UploadFile = File(...),
):
    raw = await file.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(400, "帧过大")
    url = f"{_addon_base()}/api/enroll/{session_id}/frame"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(
                url,
                headers=_relay_headers(user.id or 0),
                files={"file": ("frame.jpg", raw, file.content_type or "image/jpeg")},
            )
    except httpx.HTTPError as e:
        raise HTTPException(502, f"中继失败: {e}") from e
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text)
    data = r.json()
    if data.get("done") and data.get("face_status") == "accepted":
        user.face_status = "accepted"
        session.add(user)
        await session.commit()
    # 不落盘：raw 用完即弃
    return {
        "ok": bool(data.get("ok")),
        "hint": data.get("hint"),
        "reason": data.get("reason"),
        "progress": data.get("progress"),
        "needed": data.get("needed"),
        "done": bool(data.get("done")),
        "face_status": data.get("face_status") or user.face_status,
    }


@router.post("/session/{session_id}/cancel")
async def session_cancel(
    session_id: str,
    user: User = Depends(current_user),
):
    url = f"{_addon_base()}/api/enroll/{session_id}/cancel"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(url, headers=_relay_headers(user.id or 0))
    except httpx.HTTPError:
        pass
    return {"ok": True}


class StatusPushBody(BaseModel):
    user_id: int
    face_status: str = Field(pattern="^(none|pending|accepted|verified|rejected)$")


def _check_relay(x_relay_token: str | None) -> None:
    expected = getattr(settings, "smartcenter_relay_token", None) or settings.hmac_cloud_secret
    if not x_relay_token or x_relay_token != expected:
        raise HTTPException(401, "relay_unauthorized")


@router.post("/status/push")
async def status_push(
    body: StatusPushBody,
    session: AsyncSession = Depends(get_session),
    x_relay_token: str | None = Header(default=None, alias="X-Lobn-Relay-Token"),
):
    """Add-on → 云端：同步 face_status 展示（verified / pending 等）。"""
    _check_relay(x_relay_token)
    user = (await session.exec(select(User).where(User.id == body.user_id))).first()
    if not user:
        raise HTTPException(404, "user_not_found")
    user.face_status = body.face_status
    session.add(user)
    await session.commit()
    return {"ok": True, "user_id": body.user_id, "face_status": body.face_status}


@router.get("/users/search")
async def users_search(
    q: str = "",
    session: AsyncSession = Depends(get_session),
    x_relay_token: str | None = Header(default=None, alias="X-Lobn-Relay-Token"),
    limit: int = 20,
):
    """店内 Add-on 反查学员（中继 token）；供采集页搜索选人。"""
    from sqlalchemy import or_, cast, String

    _check_relay(x_relay_token)
    q = (q or "").strip()
    if not q:
        return {"items": []}
    like = f"%{q}%"
    rows = (
        await session.exec(
            select(User)
            .where(
                or_(
                    User.nickname.like(like),  # type: ignore[attr-defined]
                    User.phone.like(like),  # type: ignore[attr-defined]
                    cast(User.id, String).like(like),
                )
            )
            .limit(min(50, max(1, limit)))
        )
    ).all()
    return {
        "items": [
            {
                "user_id": str(u.id),
                "display_name": u.nickname or "",
                "face_status": u.face_status or "none",
                "phone": (u.phone or "")[-4:] if u.phone else "",
            }
            for u in rows
        ]
    }
