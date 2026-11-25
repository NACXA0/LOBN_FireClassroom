from __future__ import annotations

import time
from typing import Optional

from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    openid: str = Field(index=True, unique=True)
    nickname: str = ""
    phone: str = ""
    face_status: str = "none"  # none|pending|accepted|rejected
    is_staff_cloud: bool = False
    created_at: float = Field(default_factory=time.time)


class Room(SQLModel, table=True):
    """默认单教室。大门与本教室预约无关，但需展示状态；里门由总控放行。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    enabled: bool = True
    # 大门：前期无硬件连接 → disconnected
    gate_connected: bool = False
    gate_status: str = "disconnected"  # disconnected|unknown|open|closed|fault
    gate_updated_at: float = 0.0
    # 里门：教室门，总控脉冲对象
    inner_status: str = "unknown"  # unknown|open|closed|fault
    inner_updated_at: float = 0.0


class Booking(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    room_id: int = Field(index=True)
    start_ts: float
    end_ts: float
    status: str = Field(default="pending_pay", index=True)  # pending_pay|pending_confirm|booked|active|done|cancelled
    order_id: str = Field(default="", index=True)
    minutes: int = 0
    created_at: float = Field(default_factory=time.time, index=True)


class LedgerAccount(SQLModel, table=True):
    user_id: int = Field(primary_key=True)
    balance_minutes: int = 0
    frozen_minutes: int = 0


class LedgerEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    delta: int
    kind: str = Field(index=True)
    ref_type: str = ""
    ref_id: str = ""
    idempotency_key: str = Field(index=True, unique=True)
    created_at: float = Field(default_factory=time.time, index=True)


class Coupon(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(unique=True, index=True)
    title: str
    gift_minutes: int = 0
    enabled: bool = True


class UserCoupon(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    coupon_id: int
    status: str = Field(default="claimed", index=True)  # claimed|used
    created_at: float = Field(default_factory=time.time, index=True)


class Voucher(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(unique=True, index=True)
    platform: str = "self"  # self|meituan|douyin
    status: str = Field(default="unused", index=True)  # unused|used
    minutes: int = 0
    session: bool = False
    bound_user_id: Optional[int] = None
    created_at: float = Field(default_factory=time.time, index=True)


class Grant(SQLModel, table=True):
    grant_id: str = Field(primary_key=True)
    user_id: int = Field(index=True)
    room_id: int
    source: str = "booking"
    order_id: str = Field(default="", index=True)
    voucher_id: Optional[int] = None
    window_start: float = Field(index=True)
    window_end: float = Field(index=True)
    status: str = Field(default="pending", index=True)  # pending|opened|denied|unknown
    correlation_id: str = ""
    opened_command_id: str = ""
    created_at: float = Field(default_factory=time.time)


class FaceStaging(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    path: str
    expires_at: float = Field(index=True)
    status: str = Field(default="pending", index=True)  # pending|accepted|rejected|expired
    created_at: float = Field(default_factory=time.time)


class DoorOpenRequest(SQLModel, table=True):
    """小程序按钮开门：云端排队，总控拉取后执行脉冲。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    grant_id: str = Field(index=True)
    user_id: int = Field(index=True)
    room_id: int = Field(default=1, index=True)
    status: str = Field(default="pending", index=True)  # pending|consumed|expired|cancelled
    created_at: float = Field(default_factory=time.time, index=True)
    consumed_at: float = 0.0


class SiteSettings(SQLModel, table=True):
    """单行站点配置：开门 + Cal 风格预约规则 + 品牌。id 固定为 1。"""

    id: Optional[int] = Field(default=1, primary_key=True)
    button_open_enabled: bool = True
    face_auto_open: bool = True
    require_face_to_open: bool = False
    grant_window_lead_sec: int = 600
    open_minute_start: int = 0
    open_minute_end: int = 1440
    # 星期掩码 bit0=周一 … bit6=周日，127=全周
    weekday_mask: int = 127
    # 预约规则（对齐 Cal.com：notice / buffer / limits / slot）
    slot_minutes: int = 30
    min_notice_minutes: int = 30
    max_advance_days: int = 14
    buffer_minutes: int = 0
    max_bookings_per_day: int = 0  # 0=不限
    cancel_min_notice_minutes: int = 60
    booking_requires_confirm: bool = False
    allowed_durations: str = "30,60,90,120"
    # 通知
    notify_before_minutes: int = 30
    wecom_notify_bookings: bool = False
    # 品牌 / 发票
    display_name: str = "消防教室"
    welcome_message: str = ""
    invoice_title: str = ""
    invoice_tax_no: str = ""
    updated_at: float = Field(default_factory=time.time)


class AdminEvent(SQLModel, table=True):
    """管理操作与系统事件日志（长期运行只追加，定期可归档）。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    ts: float = Field(default_factory=time.time, index=True)
    actor: str = Field(default="system", index=True)
    action: str = Field(index=True)
    detail: str = ""
    ref_type: str = ""
    ref_id: str = ""


class RefreshToken(SQLModel, table=True):
    jti: str = Field(primary_key=True)
    user_id: int = Field(index=True)
    expires_at: float = Field(index=True)
    revoked: bool = False
