from __future__ import annotations

from typing import Protocol

from app.models import Voucher


class VoucherAdapter(Protocol):
    async def redeem(self, voucher: Voucher) -> tuple[bool, str]: ...
