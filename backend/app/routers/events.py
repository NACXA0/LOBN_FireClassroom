from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import ClientEvent, User
from app.schemas import ClientEventBody
from app.security.jwt_auth import current_user_optional

router = APIRouter(prefix="/api/events", tags=["埋点"])

_ALLOWED_TABS = {"drill", "room", "mine"}


@router.post("")
async def track_event(
    body: ClientEventBody,
    session: AsyncSession = Depends(get_session),
    user: User | None = Depends(current_user_optional),
):
    tab = (body.tab or "").strip()
    event = (body.event or "").strip()[:64]
    if tab not in _ALLOWED_TABS or not event:
        return {"ok": False}
    row = ClientEvent(
        user_id=(user.id if user else 0) or 0,
        tab=tab,
        event=event,
        success=bool(body.success),
        detail=(body.detail or "")[:512],
    )
    session.add(row)
    await session.commit()
    return {"ok": True}
