from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

from app.config import settings
from app.db import init_db, session_factory
from app.logging_setup import setup_logging
from app.routers import admin, auth, booking, door_request, face, grants, marketing, rooms, timecard
from app.services.maintenance import maintenance_loop, run_maintenance_once
from app.services.marketing import ensure_demo_vouchers


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    settings.validate_boot()
    await init_db()
    async with session_factory()() as session:
        await ensure_demo_vouchers(session)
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
app.include_router(timecard.router)
app.include_router(marketing.router)
app.include_router(face.router)
app.include_router(door_request.router)
app.include_router(grants.router)
app.include_router(admin.router)


@app.exception_handler(HTTPException)
async def http_exc(_: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/health")
async def health():
    return {"ok": True, "service": "lobn-fireclassroom"}
