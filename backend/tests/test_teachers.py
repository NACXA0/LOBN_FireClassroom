from __future__ import annotations

import asyncio
import time

import pytest

from tests.helpers_shop import buy_visits, store_path
from sqlmodel import select

from app.db import session_factory
from app.models import Booking, NotifyOutbox
from app.services import booking as booking_svc
from app.services import outbox as outbox_svc


async def _staff(client):
    r = await client.post("/api/admin/login", json={"username": "admin", "password": "admin123"})
    return r.json()["access_token"]


async def _user(client, code: str):
    r = await client.post("/api/auth/wechat", json={"code": code})
    return r.json()["access_token"]


async def _prep_policy(client, staff: str, **extra):
    body = {"min_notice_minutes": 0, "buffer_minutes": 0, **extra}
    await client.patch(
        "/api/admin/settings",
        headers={"Authorization": f"Bearer {staff}"},
        json=body,
    )


@pytest.mark.asyncio
async def test_board_has_server_ts_and_countdown(client):
    staff = await _staff(client)
    sh = {"Authorization": f"Bearer {staff}"}
    t = (
        await client.post(
            store_path("/api/admin/teachers"),
            headers=sh,
            json={"name": "王老师", "kind": "resident", "featured": True},
        )
    ).json()
    start = time.time() + 3600
    await client.post(
        store_path("/api/admin/teacher-shifts"),
        headers=sh,
        json={
            "teacher_id": t["id"],
            "room_id": 1,
            "start_ts": start,
            "end_ts": start + 3600,
            "capacity": 5,
        },
    )
    await client.post(
        store_path(f"/api/admin/teachers/{t['id']}/presence"),
        headers=sh,
        json={"on_site": True},
    )
    board = (await client.get("/api/teachers/board")).json()
    assert "server_ts" in board
    assert board["server_ts"] > 1_700_000_000_000
    assert board["next"] is not None
    assert board["next"]["teacher_name"] == "王老师"
    assert board["next"]["starts_in_sec"] > 0
    assert board["next"]["remaining"] == 5
    assert any(x["name"] == "王老师" for x in board["on_site"])
    assert any(x["name"] == "王老师" for x in board["featured"])


@pytest.mark.asyncio
async def test_capacity_concurrent_one_seat(client):
    staff = await _staff(client)
    sh = {"Authorization": f"Bearer {staff}"}
    await _prep_policy(client, staff)
    t = (
        await client.post(
            store_path("/api/admin/teachers"),
            headers=sh,
            json={"name": "满老师", "kind": "guest"},
        )
    ).json()
    start = time.time() + 7200
    end = start + 1800
    await client.post(
        store_path("/api/admin/teacher-shifts"),
        headers=sh,
        json={
            "teacher_id": t["id"],
            "room_id": 1,
            "start_ts": start,
            "end_ts": end,
            "capacity": 1,
        },
    )

    tokens = []
    for i in range(20):
        tok = await _user(client, f"cap_u{i}")
        tokens.append(tok)
        await buy_visits(
            client,
            {"Authorization": f"Bearer {tok}"},
            visits=5,
            key=f"cap_p{i}",
        )

    body = {"room_id": 1, "start_ts": start, "end_ts": end}

    async def one(tok: str):
        return await client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {tok}"},
            json=body,
        )

    results = await asyncio.gather(*[one(tok) for tok in tokens])
    oks = [r for r in results if r.status_code == 200]
    fails = [r for r in results if r.status_code == 409]
    assert len(oks) == 1, [(r.status_code, r.text) for r in results]
    assert len(fails) == 19
    for r in fails:
        assert r.json()["detail"] == "本场已满"

    factory = session_factory()
    async with factory() as session:
        rows = (
            await session.exec(
                select(Booking).where(
                    Booking.start_ts == start,
                    Booking.status.in_(["booked", "active", "pending_confirm"]),
                )
            )
        ).all()
        assert len(rows) == 1


@pytest.mark.asyncio
async def test_pending_confirm_ttl_releases_seat(client):
    staff = await _staff(client)
    sh = {"Authorization": f"Bearer {staff}"}
    await _prep_policy(
        client,
        staff,
        booking_requires_confirm=True,
        pending_confirm_ttl_sec=60,
    )
    t = (
        await client.post(
            store_path("/api/admin/teachers"),
            headers=sh,
            json={"name": "占老师"},
        )
    ).json()
    start = time.time() + 7200
    end = start + 1800
    await client.post(
        store_path("/api/admin/teacher-shifts"),
        headers=sh,
        json={
            "teacher_id": t["id"],
            "room_id": 1,
            "start_ts": start,
            "end_ts": end,
            "capacity": 1,
        },
    )
    tok = await _user(client, "ttl_u")
    h = {"Authorization": f"Bearer {tok}"}
    await buy_visits(client, h, visits=5, key="ttl_p")
    r1 = await client.post(
        "/api/bookings",
        headers=h,
        json={"room_id": 1, "start_ts": start, "end_ts": end},
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "pending_confirm"
    booking_id = r1.json()["id"]

    factory = session_factory()
    async with factory() as session:
        b = await session.get(Booking, booking_id)
        assert b is not None
        b.created_at = time.time() - 1200
        await session.commit()
        n = await booking_svc.expire_pending_confirm(session)
        assert n >= 1
        await session.refresh(b)
        assert b.status == "cancelled"

    tok2 = await _user(client, "ttl_u2")
    h2 = {"Authorization": f"Bearer {tok2}"}
    await buy_visits(client, h2, visits=5, key="ttl_p2")
    r2 = await client.post(
        "/api/bookings",
        headers=h2,
        json={"room_id": 1, "start_ts": start, "end_ts": end},
    )
    assert r2.status_code == 200, r2.text


@pytest.mark.asyncio
async def test_outbox_class_soon_dedupe(client):
    staff = await _staff(client)
    await _prep_policy(client, staff, notify_before_minutes=120)
    tok = await _user(client, "soon_u")
    h = {"Authorization": f"Bearer {tok}"}
    await buy_visits(client, h, visits=5, key="soon_p")
    start = time.time() + 1800
    r = await client.post(
        "/api/bookings",
        headers=h,
        json={
            "room_id": 1,
            "start_ts": start,
            "end_ts": start + 1800,
            "accepted_subscribe_keys": ["booking_confirm"],
        },
    )
    assert r.status_code == 200
    booking_id = str(r.json()["id"])

    factory = session_factory()
    async with factory() as session:
        n1 = await outbox_svc.enqueue_class_soon(session)
        n2 = await outbox_svc.enqueue_class_soon(session)
        assert n1 >= 1
        assert n2 == 0
        rows = (
            await session.exec(
                select(NotifyOutbox).where(
                    NotifyOutbox.template_key == "class_soon",
                    NotifyOutbox.ref_id == booking_id,
                )
            )
        ).all()
        assert len(rows) == 1
        # booking_confirm 也应有一行（无模板 → skipped）
        conf = (
            await session.exec(
                select(NotifyOutbox).where(
                    NotifyOutbox.template_key == "booking_confirm",
                    NotifyOutbox.ref_id == booking_id,
                )
            )
        ).all()
        assert len(conf) == 1
        assert conf[0].status == "skipped"
