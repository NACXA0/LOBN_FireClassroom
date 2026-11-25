from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import PrintJob, User
from app.schemas import PrintJobBody
from app.security.hmac_auth import request_store_id, require_cloud_hmac
from app.security.jwt_auth import current_user
from app.services import print_jobs as print_svc

router = APIRouter(tags=["打印"])


@router.post("/api/print/jobs")
async def create_print_job(
    body: PrintJobBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    job = await print_svc.enqueue(session, user_id=user.id or 0, booking_id=body.booking_id)
    return {"ok": True, "job_id": job.id, "message": "已提交，请到前台取纸"}


@router.get("/internal/print/jobs/pending")
async def print_pending(
    request: Request,
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    return {"items": await print_svc.pending_jobs(session, store_id=request_store_id(request))}


@router.post("/internal/print/jobs/{job_id}/consume")
async def print_consume(
    job_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
    _body: bytes = Depends(require_cloud_hmac),
):
    existing = await session.get(PrintJob, job_id)
    if existing is not None and int(existing.store_id or 1) != request_store_id(request):
        raise HTTPException(403, "打印任务不属于本店")
    row = await print_svc.consume(session, job_id, ok=True)
    return {"ok": True, "status": row.status}
