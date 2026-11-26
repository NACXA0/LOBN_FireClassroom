#!/usr/bin/env python3
"""上线前清除【示例】商品与活动。用法: uv run python scripts/purge_demo.py"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def main() -> None:
    from app.config import settings
    from app.db import init_db, session_factory
    from app.models import Coupon, Product
    from sqlmodel import select

    if settings.is_prod or settings.app_env == "production":
        print("拒绝：生产环境请先确认后再改脚本白名单")
        raise SystemExit(2)
    await init_db()
    async with session_factory()() as session:
        products = list((await session.exec(select(Product).where(Product.is_demo == True))).all())  # noqa: E712
        coupons = list((await session.exec(select(Coupon).where(Coupon.is_demo == True))).all())  # noqa: E712
        for c in coupons:
            await session.delete(c)
        for p in products:
            await session.delete(p)
        await session.commit()
        print(f"已删除示例商品 {len(products)}、活动 {len(coupons)}")


if __name__ == "__main__":
    asyncio.run(main())
