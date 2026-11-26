"""支付端口：微信 APIv3 + 开发态模拟。"""

from __future__ import annotations

from app.config import settings
from app.services.payments.port import PaymentPort
from app.services.payments.simulate import SimulatePayAdapter
from app.services.payments.wechat_v3 import WechatPayV3Adapter


def get_payment_port() -> PaymentPort:
    if settings.simulate_payment and not settings.is_prod and settings.app_env != "production":
        return SimulatePayAdapter()
    return WechatPayV3Adapter()


__all__ = ["PaymentPort", "get_payment_port", "SimulatePayAdapter", "WechatPayV3Adapter"]
