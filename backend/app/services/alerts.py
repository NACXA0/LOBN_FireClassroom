"""传感器告警收件箱：只存与展示，不发继电器。"""

from __future__ import annotations

import json
import time
from typing import Any

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import SensorAlert


async def upsert_from_center(session: AsyncSession, payload: dict[str, Any]) -> SensorAlert:
    alert_id = str(payload.get("alert_id") or "").strip()
    if not alert_id:
        raise ValueError("缺少 alert_id")
    row = await session.get(SensorAlert, alert_id)
    if row is None:
        row = SensorAlert(alert_id=alert_id)
        session.add(row)
    row.code = str(payload.get("code") or row.code)
    row.severity = str(payload.get("severity") or row.severity or "warning")
    row.source = str(payload.get("source") or "center")
    row.sensor = str(payload.get("sensor") or "")
    row.summary = str(payload.get("summary") or "")
    # 总控自动抑制：云端显示 suppressed，不覆盖店员已确认
    incoming_state = str(payload.get("state") or "open")
    if row.state not in ("acked", "ignored"):
        row.state = incoming_state
    row.handled_by = str(payload.get("handled_by") or row.handled_by or "center")
    detail = payload.get("detail") or {}
    row.detail_json = json.dumps(detail, ensure_ascii=False) if isinstance(detail, dict) else "{}"
    row.updated_at = time.time()
    if not row.created_at:
        row.created_at = float(payload.get("ts") or time.time())
    await session.commit()
    await session.refresh(row)
    return row


async def list_alerts(
    session: AsyncSession,
    *,
    state: str | None = None,
    limit: int = 50,
) -> list[SensorAlert]:
    stmt = select(SensorAlert).order_by(col(SensorAlert.created_at).desc()).limit(limit)
    if state:
        stmt = stmt.where(SensorAlert.state == state)
    result = await session.exec(stmt)
    return list(result.all())


async def staff_set_state(
    session: AsyncSession,
    alert_id: str,
    state: str,
    *,
    note: str = "",
    reenable_sensor: str = "",
) -> SensorAlert:
    if state not in ("acked", "ignored", "recovered"):
        raise ValueError("state 仅允许 acked|ignored|recovered")
    row = await session.get(SensorAlert, alert_id)
    if row is None:
        raise ValueError("告警不存在")
    row.state = state
    row.handled_by = "admin"
    row.note = note or row.note
    row.reenable_sensor = reenable_sensor or ""
    row.ack_pending_pull = True
    row.updated_at = time.time()
    await session.commit()
    await session.refresh(row)
    return row


async def pending_acks(session: AsyncSession) -> list[dict[str, Any]]:
    result = await session.exec(
        select(SensorAlert).where(SensorAlert.ack_pending_pull == True)  # noqa: E712
    )
    rows = list(result.all())
    out = []
    for r in rows:
        item = {
            "alert_id": r.alert_id,
            "state": r.state,
            "note": r.note,
            "handled_by": r.handled_by,
        }
        if r.reenable_sensor:
            item["reenable_sensor"] = r.reenable_sensor
        out.append(item)
    return out


async def mark_pulled(session: AsyncSession, alert_id: str) -> bool:
    row = await session.get(SensorAlert, alert_id)
    if row is None:
        return False
    row.ack_pending_pull = False
    row.reenable_sensor = ""
    row.updated_at = time.time()
    await session.commit()
    return True


def public_dict(row: SensorAlert) -> dict[str, Any]:
    try:
        detail = json.loads(row.detail_json or "{}")
    except json.JSONDecodeError:
        detail = {}
    return {
        "schema": "alert.v1",
        "alert_id": row.alert_id,
        "code": row.code,
        "severity": row.severity,
        "source": row.source,
        "sensor": row.sensor,
        "summary": row.summary,
        "state": row.state,
        "handled_by": row.handled_by,
        "detail": detail,
        "note": row.note,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }
