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
    cors_origins: list[str] = Field(default_factory=lambda: ["*"])
    default_room_name: str = "消防教室A"
    grant_window_lead_sec: int = 600
    face_staging_ttl_sec: int = 900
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

    def data_path(self) -> Path:
        p = Path(self.data_dir)
        if not p.is_absolute():
            p = ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    def validate_boot(self) -> None:
        if self.is_prod and self.simulate_payment:
            raise SystemExit("is_prod=true 时禁止 simulate_payment=true")
        if self.app_env == "production" and self.simulate_payment:
            raise SystemExit("生产环境禁止 simulate_payment=true")


def load_settings() -> Settings:
    cfg_path = ROOT / "config.yaml"
    data: dict = {}
    if cfg_path.exists():
        data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    settings = Settings(**data)
    settings.validate_boot()
    return settings


settings = load_settings()
