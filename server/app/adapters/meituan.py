from __future__ import annotations

from app.models import Voucher


class MeituanAdapter:
    async def redeem(self, voucher: Voucher) -> tuple[bool, str]:
        return False, "美团核销暂不可用（未配置商户密钥）"
