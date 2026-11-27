from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LOBN_", extra="ignore")

    app_env: str = "development"
    # false：管理后台店员鉴权默认通过（开发）；true：强制校验 JWT / 口令
    is_prod: bool = False
    simulate_payment: bool = True
    host: str = "0.0.0.0"
    port: int = 8900
    data_dir: str = "data"
    timezone: str = "Asia/Shanghai"
    jwt_secret: str = "change-me-jwt"
    jwt_refresh_secret: str = "change-me-refresh"
    hmac_cloud_secret: str = "replace-cloud-hmac-b"
    wechat_appid: str = ""
    wechat_secret: str = ""
    # 管理端登录小程序码环境：release | trial | develop
    wechat_mp_env: str = "release"
    # 微信商户 APIv3（小程序支付）；生产须齐全
    wechat_mch_id: str = ""
    wechat_mch_serial_no: str = ""
    wechat_apiv3_key: str = ""
    wechat_mch_private_key_path: str = ""  # PEM 私钥路径
    wechat_notify_base_url: str = ""  # 如 https://api.example.com，回调拼 /api/pay/notify/wechat
    pay_order_ttl_sec: int = 1800  # 未付关单
    cors_origins: list[str] = Field(default_factory=lambda: ["*"])
    default_room_name: str = "消防教室A"
    grant_window_lead_sec: int = 600
    face_staging_ttl_sec: int = 900
    # 店内 SmartCenter Add-on 基址（店主动连出中继）；空则会话接口 503
    smartcenter_base_url: str = ""
    # 与 Add-on cloud_hmac_secret 一致；空则回落 hmac_cloud_secret
    smartcenter_relay_token: str = ""
    staff_username: str = "admin"
    # pbkdf2_hmac(sha256, password, salt=lobn-staff-v1, 120000).hex()；默认口令 admin123
    staff_password_hash: str = "c00835e11ab55236f06d21e69bab3470606181acb355373004b69c10ee306aaf"
    # 全站管理员手机号（可多个）；生产以微信扫码绑定，不再共用 admin 口令
    admin_phones: list[str] = Field(default_factory=list)
    maintenance_interval_sec: int = 60
    face_pending_batch: int = 5
    nonce_cache_max: int = 10000
    log_retention: str = "14 days"
    log_rotation: str = "10 MB"
    # 微信订阅消息模板；空则出站记 skipped，不调微信
    subscribe_tmpl_booking_confirm: str = ""
    subscribe_tmpl_class_soon: str = ""
    # 公共媒体 ESA/CDN 根（无尾斜杠）；空则客户端回落 API 同源 /uploads
    media_public_base: str = ""
    # 管理控制台总开关（START.sh 可写 data/admin_console.enabled 覆盖）
    admin_console_enabled: bool = True
    # 各身份开启时段：weekdays 1=周一…7=周日；hour_start/hour_end 为 0–23（含）
    staff_access_windows: dict = Field(
        default_factory=lambda: {
            "admin": {"weekdays": [1, 2, 3, 4, 5, 6, 7], "hour_start": 4, "hour_end": 22},
            "manager": {"weekdays": [1, 2, 3, 4, 5, 6, 7], "hour_start": 4, "hour_end": 22},
            "ops": {"weekdays": [1, 2, 3, 4, 5, 6, 7], "hour_start": 4, "hour_end": 22},
        }
    )

    def data_path(self) -> Path:
        p = Path(self.data_dir)
        if not p.is_absolute():
            p = ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    def wechat_pay_configured(self) -> bool:
        return bool(
            self.wechat_appid
            and self.wechat_mch_id
            and self.wechat_mch_serial_no
            and self.wechat_apiv3_key
            and self.wechat_mch_private_key_path
            and self.wechat_notify_base_url
        )

    def validate_boot(self) -> None:
        if self.is_prod and self.simulate_payment:
            raise SystemExit("is_prod=true 时禁止 simulate_payment=true")
        if self.app_env == "production" and self.simulate_payment:
            raise SystemExit("生产环境禁止 simulate_payment=true")
        if (self.is_prod or self.app_env == "production") and not self.wechat_pay_configured():
            raise SystemExit(
                "生产环境须配置微信商户支付："
                "wechat_appid/mch_id/mch_serial_no/apiv3_key/mch_private_key_path/notify_base_url"
            )


def load_settings() -> Settings:
    cfg_path = ROOT / "config.yaml"
    data: dict = {}
    if cfg_path.exists():
        data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    settings = Settings(**data)
    settings.validate_boot()
    return settings


settings = load_settings()
