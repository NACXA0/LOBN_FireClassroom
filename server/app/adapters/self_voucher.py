from __future__ import annotations

from app.models import Voucher


class SelfVoucherAdapter:
    async def redeem(self, voucher: Voucher) -> tuple[bool, str]:
        return True, "自建券核销成功"
