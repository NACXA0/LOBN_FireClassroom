from __future__ import annotations

import json
import time
from typing import Any

from app.services.payments.port import NotifyResult, PrepayResult, RefundResult


class SimulatePayAdapter:
    """仅非生产：跳过微信收银台，显式确认或下单后自动完成。"""

    async def create_jsapi_prepay(
        self,
        *,
        out_trade_no: str,
        amount_fen: int,
        description: str,
        openid: str,
        notify_url: str,
    ) -> PrepayResult:
        _ = amount_fen, description, openid, notify_url
        return PrepayResult(
            out_trade_no=out_trade_no,
            prepay_id=f"sim_prepay_{out_trade_no}",
            pay_params={
                "simulated": True,
                "timeStamp": str(int(time.time())),
                "nonceStr": out_trade_no[-16:],
                "package": f"prepay_id=sim_prepay_{out_trade_no}",
                "signType": "RSA",
                "paySign": "SIMULATE",
            },
            channel="simulate",
        )

    async def handle_notify(self, headers: dict[str, str], body: bytes) -> NotifyResult:
        _ = headers
        data = json.loads(body.decode() or "{}")
        return NotifyResult(
            out_trade_no=str(data.get("out_trade_no") or ""),
            transaction_id=str(data.get("transaction_id") or f"sim_tx_{int(time.time())}"),
            amount_fen=int(data.get("amount_fen") or 0),
            success=True,
            raw=data,
        )

    async def query_order(self, *, out_trade_no: str) -> NotifyResult | None:
        return NotifyResult(
            out_trade_no=out_trade_no,
            transaction_id=f"sim_tx_{out_trade_no}",
            amount_fen=0,
            success=True,
            raw={"trade_state": "SUCCESS"},
        )

    async def close_order(self, *, out_trade_no: str) -> None:
        _ = out_trade_no

    async def refund(
        self,
        *,
        out_trade_no: str,
        out_refund_no: str,
        total_fen: int,
        refund_fen: int,
        reason: str,
        notify_url: str = "",
    ) -> RefundResult:
        _ = out_trade_no, total_fen, reason, notify_url
        return RefundResult(
            out_refund_no=out_refund_no,
            refund_id=f"sim_rf_{out_refund_no}",
            status="SUCCESS",
            amount_fen=refund_fen,
        )

    async def query_refund(self, *, out_refund_no: str) -> RefundResult | None:
        return RefundResult(
            out_refund_no=out_refund_no,
            refund_id=f"sim_rf_{out_refund_no}",
            status="SUCCESS",
            amount_fen=0,
        )
