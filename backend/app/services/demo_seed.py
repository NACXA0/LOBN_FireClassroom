"""非生产示例：多门店 + 管理员/店长/运维三角色账号 + 业务样例。"""

from __future__ import annotations

import json
import time

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.models import (
    Booking,
    CenterHeartbeat,
    Course,
    CourseMaterial,
    LedgerAccount,
    Quiz,
    QuizQuestion,
    Room,
    StaffAccount,
    StaffStoreRole,
    Store,
    Teacher,
    TeacherPresence,
    TeacherShift,
    User,
)
from app.security.staff_auth import (
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_OPS,
    create_staff_token,
    load_principal_for_account,
    normalize_phone,
    token_for_principal,
)
from app.services import stores as stores_svc

# 开发态固定示例手机号（登录用 persona 名或手机号）
DEMO_ADMIN_PHONE = "13800000001"
DEMO_MANAGER_PHONE = "13800000002"
DEMO_OPS_PHONE = "13800000003"

DEMO_PERSONAS = {
    "admin": {"phone": DEMO_ADMIN_PHONE, "label": "管理员", "role": "admin"},
    "manager": {"phone": DEMO_MANAGER_PHONE, "label": "店长", "role": "manager"},
    "ops": {"phone": DEMO_OPS_PHONE, "label": "运维", "role": "ops"},
    "店长": {"phone": DEMO_MANAGER_PHONE, "label": "店长", "role": "manager"},
    "运维": {"phone": DEMO_OPS_PHONE, "label": "运维", "role": "ops"},
    "管理员": {"phone": DEMO_ADMIN_PHONE, "label": "管理员", "role": "admin"},
}


def ensure_demo_admin_phones() -> None:
    """保留钩子：管理员识别见 staff_auth.is_admin_phone（开发固定 13800000001）。"""
    return


async def ensure_demo_stores(session: AsyncSession) -> list[Store]:
    await stores_svc.ensure_default_store(session)
    stores = list((await session.exec(select(Store).order_by(Store.id))).all())
    if len(stores) >= 2:
        # 补全资料（幂等）
        for s in stores:
            changed = False
            if not (s.address or "").strip():
                s.address = f"示例市示例区{s.name or '消防'}路 1 号"
                changed = True
            if not (s.address_short or "").strip():
                s.address_short = (s.name or "门店")[:12]
                changed = True
            if not s.emergency_phone:
                s.emergency_phone = "119"
                changed = True
            if not (s.wifi_ssid or "").strip():
                s.wifi_ssid = f"LOBN-{s.id or 1}"
                s.wifi_password = "lobn-demo"
                s.wifi_connect_enabled = True
                changed = True
            if changed:
                session.add(s)
        await session.commit()
        return list((await session.exec(select(Store).order_by(Store.id))).all())

    first = stores[0] if stores else None
    if first:
        first.name = first.name if first.name and first.name not in ("消防教室", settings.default_room_name) else "南城消防教室"
        first.address = first.address or "示例市南城区消防路 1 号"
        first.address_short = first.address_short or "南城店"
        first.emergency_phone = first.emergency_phone or "119"
        first.wifi_ssid = first.wifi_ssid or "LOBN-Nancheng"
        first.wifi_password = first.wifi_password or "lobn-demo"
        first.wifi_connect_enabled = True
        first.service_phones = first.service_phones or '[{"label":"前台","phone":"13800001111"}]'
        first.has_gate = True
        first.has_inner = True
        session.add(first)
        room = await session.get(Room, first.room_id)
        if room and room.name != first.name:
            room.name = first.name
            session.add(room)

    room2 = Room(
        name="北城消防教室",
        enabled=True,
    )
    session.add(room2)
    await session.flush()
    store2 = Store(
        name="北城消防教室",
        room_id=room2.id or 2,
        address="示例市北城区训练大道 88 号",
        address_short="北城店",
        has_gate=True,
        has_inner=True,
        emergency_phone="119",
        wifi_ssid="LOBN-Beicheng",
        wifi_password="lobn-demo",
        wifi_connect_enabled=True,
        service_phones='[{"label":"前台","phone":"13800002222"}]',
        enabled=True,
        sort_order=1,
    )
    session.add(store2)
    await session.commit()
    return list((await session.exec(select(Store).order_by(Store.id))).all())


async def _ensure_account(session: AsyncSession, phone: str) -> StaffAccount:
    phone_n = normalize_phone(phone)
    row = (await session.exec(select(StaffAccount).where(StaffAccount.phone == phone_n))).first()
    if row:
        return row
    row = StaffAccount(phone=phone_n, openid=None)
    session.add(row)
    await session.flush()
    return row


async def _ensure_role(session: AsyncSession, account_id: int, store_id: int, role: str) -> None:
    existing = (
        await session.exec(
            select(StaffStoreRole).where(
                StaffStoreRole.account_id == account_id,
                StaffStoreRole.store_id == store_id,
            )
        )
    ).first()
    if existing:
        if existing.role != role:
            existing.role = role
            session.add(existing)
        return
    session.add(StaffStoreRole(account_id=account_id, store_id=store_id, role=role))


async def ensure_demo_staff(session: AsyncSession) -> dict:
    """注入三角色：管理员（平台）、店长（南城）、运维（南城）。北城另配店长保证一店一长。"""
    if settings.is_prod:
        return {"skipped": True}
    ensure_demo_admin_phones()
    stores = await ensure_demo_stores(session)
    if len(stores) < 1:
        return {"stores": 0}

    admin = await _ensure_account(session, DEMO_ADMIN_PHONE)
    manager = await _ensure_account(session, DEMO_MANAGER_PHONE)
    ops = await _ensure_account(session, DEMO_OPS_PHONE)

    store_south = stores[0]
    store_north = stores[1] if len(stores) > 1 else None

    # 一店一店长：南城 → 示例店长；北城 → 若无店长则也挂到示例店长（演示多店切换）
    await _ensure_role(session, int(manager.id or 0), int(store_south.id or 0), ROLE_MANAGER)
    if store_north:
        # 北城若已有其他店长则不覆盖；否则示例店长兼管便于切店演示
        other = (
            await session.exec(
                select(StaffStoreRole).where(
                    StaffStoreRole.store_id == int(store_north.id or 0),
                    StaffStoreRole.role == ROLE_MANAGER,
                )
            )
        ).first()
        if other is None:
            await _ensure_role(session, int(manager.id or 0), int(store_north.id or 0), ROLE_MANAGER)

    await _ensure_role(session, int(ops.id or 0), int(store_south.id or 0), ROLE_OPS)
    await session.commit()

    return {
        "stores": [{"id": s.id, "name": s.name} for s in stores],
        "accounts": {
            "admin": {"phone": DEMO_ADMIN_PHONE, "id": admin.id, "role": "admin"},
            "manager": {
                "phone": DEMO_MANAGER_PHONE,
                "id": manager.id,
                "role": "manager",
                "stores": [s.id for s in stores],
            },
            "ops": {
                "phone": DEMO_OPS_PHONE,
                "id": ops.id,
                "role": "ops",
                "stores": [store_south.id],
            },
        },
        "personas": [
            {"key": "admin", "phone": DEMO_ADMIN_PHONE, "label": "管理员"},
            {"key": "manager", "phone": DEMO_MANAGER_PHONE, "label": "店长", "stores": [s.id for s in stores]},
            {"key": "ops", "phone": DEMO_OPS_PHONE, "label": "运维", "stores": [store_south.id]},
        ],
    }


async def ensure_demo_users(session: AsyncSession) -> list[User]:
    demos = [
        ("demo_user_xiaoming", "小明", "accepted"),
        ("demo_user_xiaohong", "小红", "pending"),
        ("demo_user_guest", "体验学员", "none"),
    ]
    out: list[User] = []
    for openid, nick, face in demos:
        row = (await session.exec(select(User).where(User.openid == openid))).first()
        if row is None:
            row = User(openid=openid, nickname=nick, face_status=face)
            session.add(row)
            await session.flush()
            session.add(LedgerAccount(user_id=int(row.id or 0), balance_minutes=0, frozen_minutes=0))
        else:
            if not row.nickname:
                row.nickname = nick
                session.add(row)
        out.append(row)
    await session.commit()
    return out


async def ensure_demo_heartbeats(session: AsyncSession, stores: list[Store]) -> None:
    now = time.time()
    for i, s in enumerate(stores):
        sid = int(s.id or 0)
        row = await session.get(CenterHeartbeat, sid)
        if row is None:
            row = CenterHeartbeat(id=sid)
        # 第一家在线，第二家略旧心跳 → 离线，便于大屏对比
        row.ts = now - (10 if i == 0 else 600)
        row.door_adapter = "esphome"
        row.hot_persons = 2 if i == 0 else 0
        row.version = "demo-1"
        session.add(row)
    await session.commit()


async def ensure_demo_teachers(session: AsyncSession, stores: list[Store]) -> None:
    existing = (await session.exec(select(Teacher).limit(1))).first()
    if existing:
        return
    now = time.time()
    for s in stores[:2]:
        sid = int(s.id or 1)
        room_id = int(s.room_id or 1)
        t1 = Teacher(
            school_id=sid,
            name="张教员" if sid == int(stores[0].id or 1) else "王教员",
            title="消防安全",
            kind="resident",
            featured=True,
            bio="常驻教员，负责消操示范。",
        )
        t2 = Teacher(
            school_id=sid,
            name="李教官" if sid == int(stores[0].id or 1) else "赵教官",
            title="空降",
            kind="guest",
            featured=True,
            bio="周末空降场次。",
        )
        session.add(t1)
        session.add(t2)
        await session.flush()
        session.add(
            TeacherPresence(teacher_id=int(t1.id or 0), school_id=sid, on_site=True, since_ts=now)
        )
        for i, tid in enumerate([t1.id, t2.id]):
            start = now + (i + 1) * 3600
            session.add(
                TeacherShift(
                    school_id=sid,
                    teacher_id=int(tid or 0),
                    room_id=room_id,
                    start_ts=start,
                    end_ts=start + 2 * 3600,
                    capacity=12,
                )
            )
    await session.commit()


async def ensure_demo_courses(session: AsyncSession) -> None:
    if (await session.exec(select(Course).limit(1))).first():
        return
    c1 = Course(title="消火栓与灭火器", cover_url="", sort_order=1)
    c2 = Course(title="疏散与报警", cover_url="", sort_order=2)
    session.add(c1)
    session.add(c2)
    await session.flush()
    session.add(
        CourseMaterial(
            course_id=int(c1.id or 0),
            title="灭火器图示",
            kind="images",
            file_url="",
            image_urls=json.dumps([], ensure_ascii=False),
            require_pack=False,
            sort_order=1,
        )
    )
    session.add(
        CourseMaterial(
            course_id=int(c1.id or 0),
            title="操作要点（PDF 占位）",
            kind="pdf",
            file_url="/uploads/demo/extinguisher.pdf",
            require_pack=True,
            sort_order=2,
        )
    )
    q = Quiz(title="灭火器入门测", course_id=int(c1.id or 0), require_pack=False, sort_order=1)
    session.add(q)
    await session.flush()
    session.add(
        QuizQuestion(
            quiz_id=int(q.id or 0),
            kind="single",
            stem="干粉灭火器适用于哪类火灾？",
            options=json.dumps(["A 类", "B/C 类为主", "仅电气", "仅气体"], ensure_ascii=False),
            answer=json.dumps([1], ensure_ascii=False),
            sort_order=1,
        )
    )
    session.add(
        QuizQuestion(
            quiz_id=int(q.id or 0),
            kind="judge",
            stem="灭火时应站在上风侧。",
            options=json.dumps(["正确", "错误"], ensure_ascii=False),
            answer=json.dumps([0], ensure_ascii=False),
            sort_order=2,
        )
    )
    await session.commit()


async def ensure_demo_bookings(session: AsyncSession, stores: list[Store], users: list[User]) -> None:
    if not stores or not users:
        return
    if (await session.exec(select(Booking).limit(1))).first():
        return
    now = time.time()
    day = 86400.0
    room_id = int(stores[0].room_id or 1)
    uid = int(users[0].id or 0)
    samples = [
        ("booked", now + 3600, now + 2 * 3600),
        ("active", now - 1800, now + 1800),
        ("pending_confirm", now + 4 * 3600, now + 5 * 3600),
        ("done", now - 2 * day, now - 2 * day + 3600),
        ("booked", now - day + 10 * 3600, now - day + 12 * 3600),
    ]
    for i, (status, start, end) in enumerate(samples):
        session.add(
            Booking(
                user_id=uid if i % 2 == 0 else int(users[min(1, len(users) - 1)].id or uid),
                room_id=room_id,
                start_ts=start,
                end_ts=end,
                status=status,
                minutes=max(30, int((end - start) / 60)),
                pay_kind="entitlement",
                created_at=min(start, now) - 600,
            )
        )
    await session.commit()


async def ensure_demo_bundle(session: AsyncSession) -> dict:
    """一次注入完整示例：三角色账号 + 门店 + 学员/预约/老师/课程/心跳。"""
    if settings.is_prod:
        return {"skipped": True}
    from app.services.marketing import ensure_demo_campaigns
    from app.services.shop import ensure_demo_products

    staff = await ensure_demo_staff(session)
    stores = await ensure_demo_stores(session)
    await ensure_demo_products(session)
    await ensure_demo_campaigns(session)
    users = await ensure_demo_users(session)
    await ensure_demo_teachers(session, stores)
    await ensure_demo_courses(session)
    await ensure_demo_bookings(session, stores, users)
    await ensure_demo_heartbeats(session, stores)
    return {
        "ok": True,
        "staff": staff,
        "users": len(users),
        "stores": len(stores),
    }


async def token_for_demo_persona(session: AsyncSession, persona: str) -> str:
    """开发登录：admin / manager / ops（或中文别名 / 手机号）。"""
    ensure_demo_admin_phones()
    await ensure_demo_staff(session)
    key = (persona or "admin").strip()
    meta = DEMO_PERSONAS.get(key.lower()) or DEMO_PERSONAS.get(key) or {}
    phone = meta.get("phone")
    if not phone:
        phone = normalize_phone(key)
    phone = normalize_phone(phone)

    if phone == normalize_phone(DEMO_ADMIN_PHONE) or (
        phone in {normalize_phone(x) for x in (settings.admin_phones or []) if x}
    ):
        acc = (await session.exec(select(StaffAccount).where(StaffAccount.phone == phone))).first()
        return create_staff_token(
            sub=phone,
            is_admin=True,
            account_id=acc.id if acc else None,
            store_roles={},
            active_store_id=None,
            phone=phone,
            legacy=False,
        )

    acc = (await session.exec(select(StaffAccount).where(StaffAccount.phone == phone))).first()
    if acc is None:
        raise ValueError("示例账号不存在，请先启动服务注入 demo（START.sh → 开发 → 注入示例数据）")
    principal = await load_principal_for_account(session, acc)
    return token_for_principal(principal)


def demo_personas_public() -> list[dict]:
    return [
        {
            "key": "admin",
            "phone": DEMO_ADMIN_PHONE,
            "label": "管理员",
            "hint": "平台：门店 / 店长 / 系统（无单店店务）",
            "role": ROLE_ADMIN,
        },
        {
            "key": "manager",
            "phone": DEMO_MANAGER_PHONE,
            "label": "店长",
            "hint": "南城（及北城）店务：预约、商品、人员",
            "role": ROLE_MANAGER,
        },
        {
            "key": "ops",
            "phone": DEMO_OPS_PHONE,
            "label": "运维",
            "hint": "南城现场：开门、日常",
            "role": ROLE_OPS,
        },
    ]
