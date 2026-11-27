"""教师课件上传与学员可见列表。"""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import Handout, HandoutBlock, HandoutFavorite, HandoutPublish, User
from app.security.jwt_auth import current_user, current_user_optional
from app.security.staff_auth import StaffPrincipal, current_staff
from app.services import door_queue
from app.services import handouts as ho_svc
from app.services.stores import get_store_room

router = APIRouter(tags=["课件"])


class CreateBody(BaseModel):
    title: str = "未命名课件"


class RetainBody(BaseModel):
    retain_until: float  # 0 = 长期


class TextBlockBody(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class PublishBody(BaseModel):
    store_id: int
    start_ts: float
    end_ts: float
    visibility: str  # lobby|onsite|qr


class FavBody(BaseModel):
    handout_id: int
    on: bool = True


@router.get("/api/admin/handouts")
async def teacher_list(
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    rows = await ho_svc.list_teacher_handouts(session, int(staff.teacher_id or 0))
    fav_ids = {
        int(f.handout_id)
        for f in (
            await session.exec(
                select(HandoutFavorite).where(
                    HandoutFavorite.owner_kind == "teacher",
                    HandoutFavorite.owner_id == staff.teacher_id,
                )
            )
        ).all()
    }
    return {
        "items": [
            ho_svc.handout_list_item(h, favorited=int(h.id or 0) in fav_ids) for h in rows
        ]
    }


@router.post("/api/admin/handouts")
async def teacher_create(
    body: CreateBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    row = await ho_svc.create_handout(
        session, teacher_id=int(staff.teacher_id or 0), title=body.title
    )
    return ho_svc.handout_list_item(row)


@router.patch("/api/admin/handouts/{handout_id}/retain")
async def set_retain(
    handout_id: int,
    body: RetainBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    row = await ho_svc.set_retain(
        session,
        handout_id=handout_id,
        teacher_id=int(staff.teacher_id or 0),
        retain_until=body.retain_until,
    )
    return ho_svc.handout_list_item(row)


@router.post("/api/admin/handouts/{handout_id}/blocks/text")
async def add_text(
    handout_id: int,
    body: TextBlockBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    b = await ho_svc.add_text_block(
        session,
        handout_id=handout_id,
        teacher_id=int(staff.teacher_id or 0),
        text=body.text,
    )
    return {"id": b.id, "kind": b.kind, "text_body": b.text_body, "sort_order": b.sort_order}


@router.post("/api/admin/handouts/{handout_id}/blocks/file")
async def add_file(
    handout_id: int,
    file: UploadFile = File(...),
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    b = await ho_svc.add_upload_block(
        session, handout_id=handout_id, teacher_id=int(staff.teacher_id or 0), file=file
    )
    return {
        "id": b.id,
        "kind": b.kind,
        "file_name": b.file_name,
        "mime": b.mime,
        "sort_order": b.sort_order,
    }


@router.post("/api/admin/handouts/{handout_id}/publish")
async def publish(
    handout_id: int,
    body: PublishBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    pub = await ho_svc.publish(
        session,
        handout_id=handout_id,
        teacher_id=int(staff.teacher_id or 0),
        store_id=body.store_id,
        start_ts=body.start_ts,
        end_ts=body.end_ts,
        visibility=body.visibility,
    )
    return {
        "id": pub.id,
        "visibility": pub.visibility,
        "start_ts": pub.start_ts,
        "end_ts": pub.end_ts,
        "qr_token": pub.qr_token,
    }


@router.post("/api/admin/handouts/favorite")
async def teacher_fav(
    body: FavBody,
    staff: StaffPrincipal = Depends(current_staff),
    session: AsyncSession = Depends(get_session),
):
    staff.require_teacher()
    await ho_svc.toggle_favorite(
        session,
        owner_kind="teacher",
        owner_id=int(staff.teacher_id or 0),
        handout_id=body.handout_id,
        on=body.on,
    )
    return {"ok": True}


@router.get("/api/handouts")
async def student_list(
    store_id: int | None = Query(default=None),
    user: User | None = Depends(current_user_optional),
    session: AsyncSession = Depends(get_session),
):
    store, room = await get_store_room(session, store_id)
    onsite = False
    if user:
        permit = await door_queue.current_permit(session, user, int(room.id or 0))
        onsite = bool(permit.get("allowed"))
    rows = await ho_svc.list_visible_for_user(
        session, store_id=int(store.id or 0), user_id=int(user.id or 0) if user else 0, onsite=onsite
    )
    fav_ids: set[int] = set()
    if user:
        fav_ids = {
            int(f.handout_id)
            for f in (
                await session.exec(
                    select(HandoutFavorite).where(
                        HandoutFavorite.owner_kind == "user",
                        HandoutFavorite.owner_id == user.id,
                    )
                )
            ).all()
        }
    return {
        "items": [
            ho_svc.handout_list_item(h, favorited=int(h.id or 0) in fav_ids) for h in rows
        ],
        "onsite": onsite,
    }


@router.get("/api/handouts/{handout_id}")
async def student_detail(
    handout_id: int,
    store_id: int | None = Query(default=None),
    token: str | None = Query(default=None),
    user: User | None = Depends(current_user_optional),
    session: AsyncSession = Depends(get_session),
):
    h = await session.get(Handout, handout_id)
    if not h:
        raise HTTPException(404, "课件不存在")
    now = time.time()
    if h.retain_until > 0 and h.retain_until < now:
        raise HTTPException(410, "课件已过期")
    store, room = await get_store_room(session, store_id)
    allowed = False
    if token:
        pub = (
            await session.exec(
                select(HandoutPublish).where(
                    HandoutPublish.handout_id == handout_id,
                    HandoutPublish.qr_token == token,
                    HandoutPublish.start_ts <= now,
                    HandoutPublish.end_ts >= now,
                )
            )
        ).first()
        allowed = bool(pub)
    else:
        onsite = False
        if user:
            permit = await door_queue.current_permit(session, user, int(room.id or 0))
            onsite = bool(permit.get("allowed"))
        pubs = (
            await session.exec(
                select(HandoutPublish).where(
                    HandoutPublish.handout_id == handout_id,
                    HandoutPublish.store_id == int(store.id or 0),
                    HandoutPublish.start_ts <= now,
                    HandoutPublish.end_ts >= now,
                )
            )
        ).all()
        for p in pubs:
            if p.visibility == "lobby":
                allowed = True
                break
            if p.visibility == "onsite" and onsite:
                allowed = True
                break
    if not allowed:
        raise HTTPException(403, "到店后可见" if user else "无权查看")
    blocks = (
        await session.exec(
            select(HandoutBlock)
            .where(HandoutBlock.handout_id == handout_id)
            .order_by(HandoutBlock.sort_order)
        )
    ).all()
    out_blocks = []
    for b in blocks:
        item = {"id": b.id, "kind": b.kind, "sort_order": b.sort_order, "text_body": b.text_body}
        if b.file_key:
            item["file_name"] = b.file_name
            item["url"] = ho_svc.sign_file_url(b.file_key)
        out_blocks.append(item)
    return {"id": h.id, "title": h.title, "blocks": out_blocks}


@router.post("/api/handouts/favorite")
async def user_fav(
    body: FavBody,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    await ho_svc.toggle_favorite(
        session,
        owner_kind="user",
        owner_id=int(user.id or 0),
        handout_id=body.handout_id,
        on=body.on,
    )
    return {"ok": True}


@router.get("/api/handouts/file")
async def signed_file(
    key: str = Query(...),
    exp: int = Query(...),
    sig: str = Query(...),
):
    if not ho_svc.verify_file_sig(key, exp, sig):
        raise HTTPException(403, "链接已失效")
    path = ho_svc.resolve_file_path(key)
    return FileResponse(path)
