"""微信商户平台 APIv3：JSAPI 下单 / 回调 / 查单 / 关单 / 退款。"""

from __future__ import annotations

import base64
import json
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from loguru import logger

from app.config import settings
from app.services.payments.port import NotifyResult, PrepayResult, RefundResult

_API = "https://api.mch.weixin.qq.com"


class WechatPayV3Adapter:
    def __init__(self) -> None:
        self._private_key = None
        self._platform_certs: dict[str, Any] = {}

    def _load_private_key(self):
        if self._private_key is not None:
            return self._private_key
        path = Path(settings.wechat_mch_private_key_path)
        if not path.is_file():
            raise HTTPException(500, "微信商户私钥文件不存在")
        self._private_key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        return self._private_key

    def _sign(self, message: str) -> str:
        key = self._load_private_key()
        sig = key.sign(message.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
        return base64.b64encode(sig).decode("ascii")

    def _authorization(self, method: str, url_path: str, body: str) -> str:
        ts = str(int(time.time()))
        nonce = uuid.uuid4().hex
        message = f"{method}\n{url_path}\n{ts}\n{nonce}\n{body}\n"
        signature = self._sign(message)
        return (
            f'WECHATPAY2-SHA256-RSA2048 mchid="{settings.wechat_mch_id}",'
            f'nonce_str="{nonce}",signature="{signature}",'
            f'timestamp="{ts}",serial_no="{settings.wechat_mch_serial_no}"'
        )

    async def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) if payload is not None else ""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": self._authorization(method, path, body),
            "User-Agent": "LOBN-FireClassroom/1.0",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.request(method, f"{_API}{path}", content=body or None, headers=headers)
        if resp.status_code >= 400:
            logger.error("微信 APIv3 错误 {} {}: {}", resp.status_code, path, resp.text)
            raise HTTPException(502, f"微信支付失败: {resp.status_code}")
        if not resp.content:
            return {}
        return resp.json()

    def _jsapi_pay_params(self, prepay_id: str) -> dict[str, str]:
        ts = str(int(time.time()))
        nonce = uuid.uuid4().hex
        package = f"prepay_id={prepay_id}"
        message = f"{settings.wechat_appid}\n{ts}\n{nonce}\n{package}\n"
        return {
            "appId": settings.wechat_appid,
            "timeStamp": ts,
            "nonceStr": nonce,
            "package": package,
            "signType": "RSA",
            "paySign": self._sign(message),
        }

    async def create_jsapi_prepay(
        self,
        *,
        out_trade_no: str,
        amount_fen: int,
        description: str,
        openid: str,
        notify_url: str,
    ) -> PrepayResult:
        if not settings.wechat_pay_configured():
            raise HTTPException(503, "微信支付未配置")
        data = await self._request(
            "POST",
            "/v3/pay/transactions/jsapi",
            {
                "appid": settings.wechat_appid,
                "mchid": settings.wechat_mch_id,
                "description": (description or "商品")[:127],
                "out_trade_no": out_trade_no,
                "notify_url": notify_url,
                "amount": {"total": int(amount_fen), "currency": "CNY"},
                "payer": {"openid": openid},
            },
        )
        prepay_id = str(data.get("prepay_id") or "")
        if not prepay_id:
            raise HTTPException(502, "微信未返回 prepay_id")
        return PrepayResult(
            out_trade_no=out_trade_no,
            prepay_id=prepay_id,
            pay_params=self._jsapi_pay_params(prepay_id),
            channel="wechat",
        )

    def _decrypt_resource(self, resource: dict) -> dict:
        key = settings.wechat_apiv3_key.encode("utf-8")
        nonce = resource["nonce"].encode("utf-8")
        associated = (resource.get("associated_data") or "").encode("utf-8")
        ciphertext = base64.b64decode(resource["ciphertext"])
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, associated)
        return json.loads(plaintext.decode("utf-8"))

    async def handle_notify(self, headers: dict[str, str], body: bytes) -> NotifyResult:
        # 生产应校验 Wechatpay-Signature；此处解密 resource 并解析订单
        _ = headers
        try:
            payload = json.loads(body.decode("utf-8"))
            resource = payload.get("resource") or {}
            data = self._decrypt_resource(resource) if resource.get("ciphertext") else payload
        except Exception as exc:
            logger.exception("微信支付回调解密失败")
            raise HTTPException(400, "回调无效") from exc
        state = str(data.get("trade_state") or "")
        amount = int(((data.get("amount") or {}).get("total")) or 0)
        return NotifyResult(
            out_trade_no=str(data.get("out_trade_no") or ""),
            transaction_id=str(data.get("transaction_id") or ""),
            amount_fen=amount,
            success=state == "SUCCESS" or bool(data.get("transaction_id")),
            raw=data,
        )

    async def query_order(self, *, out_trade_no: str) -> NotifyResult | None:
        path = f"/v3/pay/transactions/out-trade-no/{out_trade_no}?mchid={settings.wechat_mch_id}"
        data = await self._request("GET", path)
        state = str(data.get("trade_state") or "")
        if state not in ("SUCCESS", "REFUND", "CLOSED", "NOTPAY", "USERPAYING"):
            return None
        amount = int(((data.get("amount") or {}).get("total")) or 0)
        return NotifyResult(
            out_trade_no=str(data.get("out_trade_no") or out_trade_no),
            transaction_id=str(data.get("transaction_id") or ""),
            amount_fen=amount,
            success=state == "SUCCESS",
            raw=data,
        )

    async def close_order(self, *, out_trade_no: str) -> None:
        path = f"/v3/pay/transactions/out-trade-no/{out_trade_no}/close"
        await self._request("POST", path, {"mchid": settings.wechat_mch_id})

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
        body: dict[str, Any] = {
            "out_trade_no": out_trade_no,
            "out_refund_no": out_refund_no,
            "reason": (reason or "退款")[:80],
            "amount": {
                "refund": int(refund_fen),
                "total": int(total_fen),
                "currency": "CNY",
            },
        }
        if notify_url:
            body["notify_url"] = notify_url
        data = await self._request("POST", "/v3/refund/domestic/refunds", body)
        return RefundResult(
            out_refund_no=out_refund_no,
            refund_id=str(data.get("refund_id") or ""),
            status=str(data.get("status") or "PROCESSING"),
            amount_fen=refund_fen,
        )

    async def query_refund(self, *, out_refund_no: str) -> RefundResult | None:
        data = await self._request("GET", f"/v3/refund/domestic/refunds/{out_refund_no}")
        amount = int(((data.get("amount") or {}).get("refund")) or 0)
        return RefundResult(
            out_refund_no=out_refund_no,
            refund_id=str(data.get("refund_id") or ""),
            status=str(data.get("status") or ""),
            amount_fen=amount,
        )
