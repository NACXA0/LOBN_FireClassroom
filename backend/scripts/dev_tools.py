"""开发数据工具：架构检测 / 修复 / 注入示例 / 重建。

用法（在 backend/）:
  uv run python -m scripts.dev_tools check
  uv run python -m scripts.dev_tools fix
  uv run python -m scripts.dev_tools seed
  uv run python -m scripts.dev_tools rebuild
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _db_path() -> Path:
    from app.config import settings

    return settings.data_path() / "classroom.sqlite3"


def _expected_tables() -> dict[str, set[str]]:
    import app.models  # noqa: F401
    from sqlmodel import SQLModel

    out: dict[str, set[str]] = {}
    for table in SQLModel.metadata.tables.values():
        out[table.name] = {c.name for c in table.columns}
    return out


def _pragma_tables(conn) -> dict[str, set[str]]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
    out: dict[str, set[str]] = {}
    for (name,) in rows:
        cols = conn.execute(f"PRAGMA table_info({name})").fetchall()
        out[name] = {c[1] for c in cols}
    return out


def cmd_check() -> int:
    import sqlite3

    from app.db import _url  # noqa: F401

    path = _db_path()
    print(f"数据库: {path}")
    if not path.exists():
        print("[FAIL] 文件不存在（可先启动一次 API，或选「重建数据库」）")
        return 1

    try:
        conn = sqlite3.connect(str(path))
        conn.execute("SELECT 1")
        print("[OK] 连接成功")
    except Exception as e:
        print(f"[FAIL] 连接失败: {e}")
        return 1

    expected = _expected_tables()
    actual = _pragma_tables(conn)
    conn.close()

    missing_tables = sorted(set(expected) - set(actual))
    extra_tables = sorted(set(actual) - set(expected))
    col_issues: list[str] = []
    for t, cols in expected.items():
        if t not in actual:
            continue
        miss = sorted(cols - actual[t])
        if miss:
            col_issues.append(f"{t} 缺列: {', '.join(miss)}")

    ok = True
    if missing_tables:
        ok = False
        print("[FAIL] 缺表:", ", ".join(missing_tables))
    else:
        print(f"[OK] 表齐全（{len(expected)}）")
    if extra_tables:
        print("[WARN] 多余表:", ", ".join(extra_tables))
    if col_issues:
        ok = False
        for line in col_issues:
            print("[FAIL]", line)
    else:
        print("[OK] 模型列与库一致（已知迁移列范围内）")

    # 内容概况
    import sqlite3 as sq

    c = sq.connect(str(path))
    for label, sql in [
        ("门店", "SELECT COUNT(*) FROM store"),
        ("商品", "SELECT COUNT(*) FROM product"),
        ("老师", "SELECT COUNT(*) FROM teacher"),
        ("排班", "SELECT COUNT(*) FROM teachershift"),
        ("课程", "SELECT COUNT(*) FROM course"),
        ("测验", "SELECT COUNT(*) FROM quiz"),
    ]:
        try:
            n = c.execute(sql).fetchone()[0]
            print(f"  · {label}: {n}")
        except Exception:
            print(f"  · {label}: （表不可用）")
    c.close()
    return 0 if ok else 2


async def _init_fresh() -> None:
    import app.db as dbmod
    from app.db import init_db
    from app.services.marketing import ensure_demo_vouchers
    from app.services.shop import ensure_demo_products

    dbmod._engine = None
    dbmod._session_factory = None
    await init_db()
    factory = dbmod.session_factory()
    async with factory() as session:
        await ensure_demo_products(session)
        await ensure_demo_vouchers(session)


def cmd_fix() -> int:
    """按模型 create_all + 增量迁移；不清空业务数据。"""
    print("将执行: init_db（create_all + 列迁移）…")
    asyncio.run(_init_fresh())
    print("已修复结构。复查：")
    return cmd_check()


async def _seed() -> None:
    import app.db as dbmod
    from app.db import init_db
    from app.models import (
        Course,
        CourseMaterial,
        Quiz,
        QuizQuestion,
        Store,
        Teacher,
        TeacherPresence,
        TeacherShift,
    )
    from app.services.marketing import ensure_demo_vouchers
    from app.services.shop import ensure_demo_products
    from sqlmodel import select

    dbmod._engine = None
    dbmod._session_factory = None
    await init_db()
    factory = dbmod.session_factory()
    async with factory() as session:
        await ensure_demo_products(session)
        await ensure_demo_vouchers(session)

        store = (await session.exec(select(Store).order_by(Store.id))).first()
        if store:
            if not (store.address_short or "").strip():
                store.address_short = (store.name or "消防教室")[:12]
            if not (store.address or "").strip():
                store.address = "示例市示例区消防路 1 号"
            if not store.emergency_phone:
                store.emergency_phone = "119"
            session.add(store)

        teachers = list((await session.exec(select(Teacher))).all())
        if not teachers:
            t1 = Teacher(
                school_id=store.id if store else 1,
                name="张教员",
                title="消防安全",
                kind="resident",
                featured=True,
                bio="常驻教员，负责消操示范。",
            )
            t2 = Teacher(
                school_id=store.id if store else 1,
                name="李教官",
                title="空降",
                kind="guest",
                featured=True,
                bio="周末空降场次。",
            )
            session.add(t1)
            session.add(t2)
            await session.flush()
            session.add(TeacherPresence(teacher_id=t1.id, school_id=t1.school_id, on_site=True, since_ts=time.time()))
            now = time.time()
            room_id = store.room_id if store else 1
            for i, tid in enumerate([t1.id, t2.id]):
                start = now + (i + 1) * 3600
                session.add(
                    TeacherShift(
                        school_id=store.id if store else 1,
                        teacher_id=tid,
                        room_id=room_id,
                        start_ts=start,
                        end_ts=start + 2 * 3600,
                        capacity=12,
                    )
                )
            teachers = [t1, t2]
            print(f"[OK] 注入老师 {len(teachers)}、排班与在场")

        courses = list((await session.exec(select(Course))).all())
        if not courses:
            c1 = Course(title="消火栓与灭火器", cover_url="", sort_order=1)
            c2 = Course(title="疏散与报警", cover_url="", sort_order=2)
            session.add(c1)
            session.add(c2)
            await session.flush()
            session.add(
                CourseMaterial(
                    course_id=c1.id,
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
                    course_id=c1.id,
                    title="操作要点（PDF 占位）",
                    kind="pdf",
                    file_url="/uploads/demo/extinguisher.pdf",
                    require_pack=True,
                    sort_order=2,
                )
            )
            q = Quiz(title="灭火器入门测", course_id=c1.id, require_pack=False, sort_order=1)
            session.add(q)
            await session.flush()
            session.add(
                QuizQuestion(
                    quiz_id=q.id,
                    kind="single",
                    stem="干粉灭火器适用于哪类火灾？",
                    options=json.dumps(["A 类", "B/C 类为主", "仅电气", "仅气体"], ensure_ascii=False),
                    answer=json.dumps([1], ensure_ascii=False),
                    sort_order=1,
                )
            )
            session.add(
                QuizQuestion(
                    quiz_id=q.id,
                    kind="judge",
                    stem="灭火时应站在上风侧。",
                    options=json.dumps(["正确", "错误"], ensure_ascii=False),
                    answer=json.dumps([0], ensure_ascii=False),
                    sort_order=2,
                )
            )
            print("[OK] 注入课程、课件占位、测验")

        await session.commit()
    print("示例数据就绪（已有数据不会重复插入）")


def cmd_seed() -> int:
    asyncio.run(_seed())
    return cmd_check()


def cmd_rebuild() -> int:
    path = _db_path()
    print(f"将删除并重建: {path}")
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(path) + suffix) if suffix else path
        if p.exists():
            p.unlink()
            print(f"  已删 {p.name}")
    # 清上传演示可保留目录
    uploads = path.parent / "uploads"
    if uploads.is_dir():
        demo = uploads / "demo"
        if demo.exists():
            shutil.rmtree(demo, ignore_errors=True)
    asyncio.run(_init_fresh())
    asyncio.run(_seed())
    print("重建完成")
    return cmd_check()


def main() -> None:
    p = argparse.ArgumentParser(description="消防教室开发数据工具")
    p.add_argument("action", choices=["check", "fix", "seed", "rebuild"])
    args = p.parse_args()
    code = {"check": cmd_check, "fix": cmd_fix, "seed": cmd_seed, "rebuild": cmd_rebuild}[args.action]()
    raise SystemExit(code)


if __name__ == "__main__":
    main()
