from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class PrepayResult:
    out_trade_no: str
    prepay_id: str
    pay_params: dict[str, Any]  # 小程序 wx.requestPayment 参数
    channel: str


@dataclass
class NotifyResult:
    out_trade_no: str
    transaction_id: str
    amount_fen: int
    success: bool
    raw: dict[str, Any] | None = None


@dataclass
class RefundResult:
    out_refund_no: str
    refund_id: str
    status: str  # SUCCESS|PROCESSING|CLOSED|ABNORMAL|simulate
    amount_fen: int


class PaymentPort(Protocol):
    async def create_jsapi_prepay(
        self,
        *,
        out_trade_no: str,
        amount_fen: int,
        description: str,
        openid: str,
        notify_url: str,
    ) -> PrepayResult: ...

    async def handle_notify(self, headers: dict[str, str], body: bytes) -> NotifyResult: ...

    async def query_order(self, *, out_trade_no: str) -> NotifyResult | None: ...

    async def close_order(self, *, out_trade_no: str) -> None: ...

    async def refund(
        self,
        *,
        out_trade_no: str,
        out_refund_no: str,
        total_fen: int,
        refund_fen: int,
        reason: str,
        notify_url: str = "",
    ) -> RefundResult: ...

    async def query_refund(self, *, out_refund_no: str) -> RefundResult | None: ...
