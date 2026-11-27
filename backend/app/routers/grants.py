from __future__ import annotations

import json
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import CenterHeartbeat, Room
from app.schemas import (
    DoorConsumeBody,
    DoorReportBody,
    DoorSightingBody,
    FaceCompleteBody,
    GrantAckBody,
    HeartbeatBody,
)
from app.security.hmac_auth import request_room_id, request_store_id, require_cloud_hmac
from app.services import alerts as alert_svc
from app.services import door_policy as door_pol
from app.services import door_queue, face_staging, site_settings, stores as stores_svc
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
    room_id = request_room_id(request)
    items = await pending_grants(session, within_minutes, room_id=room_id)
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
    from app.models import Grant

    existing = await session.get(Grant, grant_id)
    if existing is not None and int(existing.room_id) != request_room_id(request):
        raise HTTPException(403, "授权不属于本店")
    try:
        g = await ack_grant(session, grant_id, body.result, body.command_id, body.correlation_id)
        await session.commit()
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "status": g.status}


@router.get("/face/pending")
async def face_pending(
    request: Request,
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    return {"items": await face_staging.pending_list(session, store_id=request_store_id(request))}


@router.post("/face/{staging_id}/complete")
async def face_complete(
    staging_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    body = FaceCompleteBody.model_validate_json(body_bytes or b"{}")
    from app.models import FaceStaging

    row = await session.get(FaceStaging, staging_id)
    if row is not None and int(row.store_id or 1) != request_store_id(request):
        raise HTTPException(403, "人脸暂存不属于本店")
    await face_staging.complete(session, staging_id, body.status)
    return {"ok": True}


@router.post("/doors/status")
async def doors_status(
    request: Request,
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    """总控上报门状态。大门未接线时保持 gate_connected=false。"""
    body = DoorReportBody.model_validate_json(body_bytes or b"{}")
    expected_room = request_room_id(request)
    if int(body.room_id) != expected_room:
        raise HTTPException(403, "room_id 与本店不匹配")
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
    request: Request,
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    return {"items": await door_queue.pending_requests(session, room_id=request_room_id(request))}


@router.post("/door/requests/{request_id}/consume")
async def door_request_consume(
    request_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    body = DoorConsumeBody.model_validate_json(body_bytes or b"{}")
    from app.models import DoorOpenRequest

    existing = await session.get(DoorOpenRequest, request_id)
    if existing is not None and int(existing.room_id) != request_room_id(request):
        raise HTTPException(403, "开门请求不属于本店")
    row = await door_queue.consume_request(
        session,
        request_id,
        result=body.result,
        command_id=body.command_id,
        passage_people=body.passage_people,
        passage_strangers=body.passage_strangers,
    )
    return {"ok": True, "status": row.status, "result": row.result, "grant_id": row.grant_id}


@router.post("/door/sighting")
async def door_sighting(
    request: Request,
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    """总控上报门口识别目击（AND 模式点按前使用，TTL 15s）。"""
    body = DoorSightingBody.model_validate_json(body_bytes or b"{}")
    store_id = request_store_id(request)
    tgt = body.target if body.target in ("gate", "inner") else "gate"
    store = await stores_svc.get_store(session, store_id, allow_disabled=True)
    cfg = door_pol.door_cfg(store, tgt)
    if not cfg.get("sense"):
        return {"ok": True, "recorded": False, "reason": "此门未启用识别"}
    row = await door_pol.record_sighting(
        session, store_id=store_id, target=tgt, user_id=int(body.user_id)
    )
    return {
        "ok": True,
        "recorded": True,
        "target": tgt,
        "user_id": body.user_id,
        "seen_at": row.seen_at,
        "ttl_sec": door_pol.SIGHTING_TTL_SEC,
        "face_pulses": bool(cfg.get("face_pulses")),
    }


@router.get("/settings")
async def internal_settings(
    request: Request,
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    row = await site_settings.get_or_create(session)
    data = site_settings.public_dict(row)
    store = await stores_svc.get_store(session, request_store_id(request), allow_disabled=True)
    policy = door_pol.store_door_policy(store)
    data["door_policy"] = policy
    # 兼容旧字段：按本店策略合成，供旧版总控读取
    data["button_open_enabled"] = bool(policy["tap_targets"])
    data["face_auto_open"] = bool(
        policy["gate"].get("face_pulses") or policy["inner"].get("face_pulses")
    )
    data["require_face_to_open"] = False
    data["gate"] = policy["gate"]
    data["inner"] = policy["inner"]
    return data


@router.post("/center/heartbeat")
async def center_heartbeat(
    request: Request,
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    body = HeartbeatBody.model_validate_json(body_bytes or b"{}")
    store_id = request_store_id(request)
    row = await session.get(CenterHeartbeat, store_id)
    if row is None:
        row = CenterHeartbeat(id=store_id)
        session.add(row)
    row.ts = time.time()
    row.door_adapter = body.door_adapter
    row.hot_persons = body.hot_persons
    row.version = body.version
    await session.commit()
    return {"ok": True, "ts": row.ts, "store_id": store_id}


@router.post("/alerts")
async def alerts_upsert(
    session: AsyncSession = Depends(get_session),
    body_bytes: bytes = Depends(require_cloud_hmac),
):
    """总控推送传感器告警（同一 alert_id 幂等）。不发继电器。"""
    try:
        payload = json.loads((body_bytes or b"{}").decode() or "{}")
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(400, "无效 JSON") from exc
    try:
        row = await alert_svc.upsert_from_center(session, payload if isinstance(payload, dict) else {})
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "alert_id": row.alert_id, "state": row.state}


@router.get("/alerts/pending-acks")
async def alerts_pending_acks(
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    return {"items": await alert_svc.pending_acks(session)}


@router.post("/alerts/{alert_id}/pulled")
async def alerts_pulled(
    alert_id: str,
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    ok = await alert_svc.mark_pulled(session, alert_id)
    if not ok:
        raise HTTPException(404, "告警不存在")
    return {"ok": True}
