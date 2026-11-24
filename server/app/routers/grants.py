from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import Room
from app.schemas import DoorConsumeBody, DoorReportBody, FaceCompleteBody, GrantAckBody
from app.security.hmac_auth import require_cloud_hmac
from app.services import door_queue, face_staging, site_settings
from app.services.classroom import apply_door_status, room_public_dict
from app.services.grants import ack_grant, pending_grants

router = APIRouter(prefix="/internal", tags=["内部-总控"])


@router.get("/grants/pending")
async def grants_pending(
    request: Request,
    within_minutes: int = 15,
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    items = await pending_grants(session, within_minutes)
    return {
        "items": [
            {
                "schema": "grant.v1",
                "grant_id": g.grant_id,
                "user_id": str(g.user_id),
                "room_id": str(g.room_id),
                "source": g.source,
                "order_id": g.order_id or None,
                "voucher_id": str(g.voucher_id) if g.voucher_id else None,
                "window_start": g.window_start,
                "window_end": g.window_end,
                "status": g.status,
                "correlation_id": g.correlation_id,
                "created_at": g.created_at,
            }
            for g in items
        ]
    }


@router.post("/grants/{grant_id}/ack")
async def grants_ack(
    grant_id: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    body = GrantAckBody.model_validate_json(body_bytes or b"{}")
    try:
        g = await ack_grant(session, grant_id, body.result, body.command_id, body.correlation_id)
        await session.commit()
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "status": g.status}


@router.get("/face/pending")
async def face_pending(
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    return {"items": await face_staging.pending_list(session)}


@router.post("/face/{staging_id}/complete")
async def face_complete(
    staging_id: int,
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    body = FaceCompleteBody.model_validate_json(body_bytes or b"{}")
    await face_staging.complete(session, staging_id, body.status)
    return {"ok": True}


@router.post("/doors/status")
async def doors_status(
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    """总控上报门状态。大门未接线时保持 gate_connected=false。"""
    body = DoorReportBody.model_validate_json(body_bytes or b"{}")
    room = await session.get(Room, body.room_id)
    if room is None:
        raise HTTPException(404, "教室不存在")
    await apply_door_status(
        session,
        room,
        gate_status=body.gate_status,
        gate_connected=body.gate_connected,
        inner_status=body.inner_status,
    )
    await session.commit()
    await session.refresh(room)
    return {"ok": True, "room": room_public_dict(room)}


@router.get("/door/requests/pending")
async def door_requests_pending(
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    return {"items": await door_queue.pending_requests(session)}


@router.post("/door/requests/{request_id}/consume")
async def door_request_consume(
    request_id: int,
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    DoorConsumeBody.model_validate_json(body_bytes or b"{}")
    row = await door_queue.consume_request(session, request_id)
    return {"ok": True, "status": row.status, "grant_id": row.grant_id}


@router.get("/settings")
async def internal_settings(
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    row = await site_settings.get_or_create(session)
    return site_settings.public_dict(row)
