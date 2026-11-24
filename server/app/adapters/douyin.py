from __future__ import annotations

from app.models import Voucher


class DouyinAdapter:
    async def redeem(self, voucher: Voucher) -> tuple[bool, str]:
        return False, "抖音核销暂不可用（未配置商户密钥）"
