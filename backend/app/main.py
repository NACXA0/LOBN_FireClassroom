from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from app.config import settings
from app.db import init_db, session_factory
from app.logging_setup import setup_logging
from app.routers import (
    admin,
    auth,
    booking,
    course_sessions,
    door_request,
    events,
    face,
    grants,
    handouts_api,
    learn,
    marketing,
    messaging_api,
    pay,
    print_api,
    rank,
    rooms,
    shop,
    site,
    teachers,
    timecard,
)
from app.services.maintenance import maintenance_loop, run_maintenance_once
from app.services.demo_seed import ensure_demo_admin_phones, ensure_demo_bundle

# backend/app/main.py → 仓库根 LOBN_FireClassroom/frontend_admin/dist（与开发目录一致）
_ADMIN_DIST = Path(__file__).resolve().parents[2] / "frontend_admin" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    settings.validate_boot()
    ensure_demo_admin_phones()
    await init_db()
    async with session_factory()() as session:
        await ensure_demo_bundle(session)
    await run_maintenance_once()
    stop = asyncio.Event()
    task = asyncio.create_task(maintenance_loop(stop), name="lobn_maintenance")
    logger.info("消防教室云端已启动 env={} port={}", settings.app_env, settings.port)
    try:
        yield
    finally:
        stop.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="消防教室云端", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(booking.router)
app.include_router(rooms.router)
app.include_router(teachers.router)
app.include_router(timecard.router)
app.include_router(marketing.router)
app.include_router(face.router)
app.include_router(door_request.router)
app.include_router(grants.router)
app.include_router(site.router)
app.include_router(shop.router)
app.include_router(pay.router)
app.include_router(learn.router)
app.include_router(rank.router)
app.include_router(print_api.router)
app.include_router(events.router)
app.include_router(course_sessions.router)
app.include_router(messaging_api.router)
app.include_router(handouts_api.router)
app.include_router(admin.router)

# 上传文件公开只读
_uploads = settings.data_path() / "uploads"
_uploads.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=_uploads), name="uploads")


@app.exception_handler(HTTPException)
async def http_exc(_: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/health")
async def health():
    return {
        "ok": True,
        "service": "lobn-fireclassroom",
        "admin_dist": _ADMIN_DIST.exists(),
    }


# 生产 / 解压部署：与开发同结构 frontend_admin/dist，由 API 同进程托管 /admin/
if _ADMIN_DIST.is_dir() and (_ADMIN_DIST / "index.html").exists():
    assets = _ADMIN_DIST / "assets"
    if assets.is_dir():
        app.mount("/admin/assets", StaticFiles(directory=assets), name="admin-assets")

    @app.get("/admin")
    @app.get("/admin/")
    async def admin_index():
        return FileResponse(_ADMIN_DIST / "index.html")

    @app.get("/admin/{full_path:path}")
    async def admin_spa(full_path: str):
        candidate = _ADMIN_DIST / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_ADMIN_DIST / "index.html")
else:
    @app.get("/admin")
    @app.get("/admin/")
    async def admin_missing():
        return JSONResponse(
            {
                "detail": "管理前端未构建",
                "hint": "开发: ./START.sh → 启动 → 开发；生产: 先编译前端或解压生产包使 frontend_admin/dist 就绪",
            },
            status_code=503,
        )
