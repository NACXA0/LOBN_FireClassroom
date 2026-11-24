from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import User
from app.security.jwt_auth import current_user
from app.services import face_staging

router = APIRouter(prefix="/api/face", tags=["人脸"])


@router.post("/enroll")
async def enroll(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    file: UploadFile = File(...),
):
    row = await face_staging.enroll(session, user, file)
    return {
        "ok": True,
        "staging_id": row.id,
        "status": row.status,
        "message": "照片仅用于办公室门禁入库，云端不长期保存，不存人脸特征",
    }
