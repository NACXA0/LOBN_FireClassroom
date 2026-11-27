from __future__ import annotations

from pydantic import BaseModel, Field


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class WechatLoginBody(BaseModel):
    code: str
    invite_code: str = ""
    nickname: str | None = Field(default=None, max_length=64)


class ProfileUpdateBody(BaseModel):
    nickname: str | None = Field(default=None, max_length=64)


class RefreshBody(BaseModel):
    refresh_token: str


class BookingCreate(BaseModel):
    room_id: int = 1
    store_id: int | None = None
    start_ts: float
    end_ts: float
    # 用户在点击同步链中 accept 的订阅模板 key（booking_confirm / class_soon）
    accepted_subscribe_keys: list[str] = Field(default_factory=list)


class DoorRequestBody(BaseModel):
    target: str = "gate"  # gate|inner
    store_id: int | None = None


class BookingOut(BaseModel):
    id: int
    room_id: int
    start_ts: float
    end_ts: float
    status: str
    order_id: str
    minutes: int


class PurchaseBody(BaseModel):
    minutes: int = Field(gt=0, le=100000)
    idempotency_key: str


class RedeemBody(BaseModel):
    code: str


class GrantAckBody(BaseModel):
    result: str
    command_id: str = ""
    correlation_id: str = ""
    detail: str = ""


class FaceCompleteBody(BaseModel):
    status: str


class ApiError(BaseModel):
    detail: str


class StaffLoginBody(BaseModel):
    username: str
    password: str


class StaffTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class StaffWxLoginBody(BaseModel):
    code: str = Field(min_length=1, max_length=128)
    phone_code: str = ""
    ticket_id: str = ""


class StaffRoleUpsertBody(BaseModel):
    phone: str = Field(min_length=6, max_length=32)
    store_id: int
    role: str = Field(pattern="^(manager|ops)$")


class DoorStatusOut(BaseModel):
    connected: bool
    status: str
    updated_at: float = 0
    label: str = ""
    note: str = ""


class RoomOut(BaseModel):
    id: int
    name: str
    enabled: bool
    gate: DoorStatusOut | None = None
    inner: DoorStatusOut | None = None


class RoomUpdateBody(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    gate_connected: bool | None = None
    gate_status: str | None = None
    inner_status: str | None = None


class DoorReportBody(BaseModel):
    room_id: int = 1
    gate_status: str | None = None
    gate_connected: bool | None = None
    inner_status: str | None = None


class DoorConsumeBody(BaseModel):
    result: str = "opened"
    command_id: str = ""
    passage_people: int = 0
    passage_strangers: int = 0


class SiteSettingsOut(BaseModel):
    button_open_enabled: bool
    face_auto_open: bool
    require_face_to_open: bool
    pir_assist_enabled: bool = True
    button_assist_enabled: bool = True
    grant_window_lead_sec: int
    open_minute_start: int
    open_minute_end: int
    weekday_mask: int = 127
    slot_minutes: int = 30
    min_notice_minutes: int = 30
    max_advance_days: int = 14
    buffer_minutes: int = 0
    max_bookings_per_day: int = 0
    cancel_min_notice_minutes: int = 60
    booking_requires_confirm: bool = False
    allowed_durations: str = "30,60,90,120"
    notify_before_minutes: int = 30
    wecom_notify_bookings: bool = False
    wecom_webhook: str = ""
    display_name: str = "消防教室"
    welcome_message: str = ""
    invoice_title: str = ""
    invoice_tax_no: str = ""
    emergency_phone: str = ""
    default_shift_capacity: int = 12
    pending_confirm_ttl_sec: int = 900
    wifi_ssid: str = ""
    wifi_password: str = ""
    wifi_connect_enabled: bool = False
    service_phones: str = "[]"
    printer_enabled: bool = False
    rank_enabled: bool = True
    points_enabled: bool = True
    points_per_hour: int = 1
    session_valid_hours: int = 0
    address: str = ""
    address_short: str = ""
    latitude: float = 0
    longitude: float = 0
    service_qr_url: str = ""
    guide_body: str = "[]"
    features_version: int = 1
    refund_auto_enabled: bool = True
    refund_fee_percent: float = 0
    updated_at: float = 0
    # 只读支付环境提示（密钥不回显）
    pay_simulate: bool = False
    pay_configured: bool = False


class SiteSettingsUpdateBody(BaseModel):
    button_open_enabled: bool | None = None
    face_auto_open: bool | None = None
    require_face_to_open: bool | None = None
    pir_assist_enabled: bool | None = None
    button_assist_enabled: bool | None = None
    grant_window_lead_sec: int | None = Field(default=None, ge=0, le=7200)
    open_minute_start: int | None = Field(default=None, ge=0, le=1440)
    open_minute_end: int | None = Field(default=None, ge=0, le=1440)
    weekday_mask: int | None = Field(default=None, ge=0, le=127)
    slot_minutes: int | None = Field(default=None, ge=5, le=240)
    min_notice_minutes: int | None = Field(default=None, ge=0, le=10080)
    max_advance_days: int | None = Field(default=None, ge=1, le=365)
    buffer_minutes: int | None = Field(default=None, ge=0, le=240)
    max_bookings_per_day: int | None = Field(default=None, ge=0, le=500)
    cancel_min_notice_minutes: int | None = Field(default=None, ge=0, le=10080)
    booking_requires_confirm: bool | None = None
    allowed_durations: str | None = None
    notify_before_minutes: int | None = Field(default=None, ge=0, le=1440)
    wecom_notify_bookings: bool | None = None
    wecom_webhook: str | None = Field(default=None, max_length=512)
    display_name: str | None = Field(default=None, max_length=64)
    welcome_message: str | None = Field(default=None, max_length=500)
    invoice_title: str | None = Field(default=None, max_length=128)
    invoice_tax_no: str | None = Field(default=None, max_length=64)
    emergency_phone: str | None = Field(default=None, max_length=32)
    default_shift_capacity: int | None = Field(default=None, ge=1, le=500)
    pending_confirm_ttl_sec: int | None = Field(default=None, ge=60, le=86400)
    wifi_ssid: str | None = Field(default=None, max_length=64)
    wifi_password: str | None = Field(default=None, max_length=128)
    wifi_connect_enabled: bool | None = None
    service_phones: str | None = None
    printer_enabled: bool | None = None
    rank_enabled: bool | None = None
    points_enabled: bool | None = None
    points_per_hour: int | None = Field(default=None, ge=0, le=1000)
    session_valid_hours: int | None = Field(default=None, ge=0, le=24)
    address: str | None = Field(default=None, max_length=200)
    address_short: str | None = Field(default=None, max_length=32)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    service_qr_url: str | None = Field(default=None, max_length=512)
    guide_body: str | None = None
    features_version: int | None = Field(default=None, ge=1, le=1000000)
    refund_auto_enabled: bool | None = None
    refund_fee_percent: float | None = Field(default=None, ge=0, le=100)


class TeacherCreateBody(BaseModel):
    name: str = Field(default="", max_length=64)
    phone: str = Field(default="", max_length=20)  # 店长按手机号绑定
    title: str = Field(default="", max_length=64)
    avatar_url: str = Field(default="", max_length=512)
    kind: str = Field(default="resident")  # resident|guest
    bio: str = Field(default="", max_length=500)
    featured: bool = False
    enabled: bool = True


class TeacherUpdateBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    title: str | None = Field(default=None, max_length=64)
    avatar_url: str | None = Field(default=None, max_length=512)
    kind: str | None = None
    bio: str | None = Field(default=None, max_length=500)
    featured: bool | None = None
    enabled: bool | None = None


class TeacherShiftCreateBody(BaseModel):
    teacher_id: int
    room_id: int = 1
    start_ts: float
    end_ts: float
    capacity: int | None = Field(default=None, ge=1, le=500)


class TeacherShiftPatchBody(BaseModel):
    capacity: int = Field(ge=1, le=500)


class TeacherPresenceBody(BaseModel):
    on_site: bool


class DateOverrideBody(BaseModel):
    day: str
    closed_all_day: bool = True
    open_minute_start: int = Field(default=0, ge=0, le=1440)
    open_minute_end: int = Field(default=1440, ge=0, le=1440)
    note: str = ""


class InvoiceCreateBody(BaseModel):
    order_id: str = ""
    ref_type: str = "booking"  # booking|product_order
    ref_id: str = ""
    title: str = Field(min_length=1, max_length=128)
    tax_no: str = Field(default="", max_length=64)
    email: str = Field(default="", max_length=128)


class RefundApplyBody(BaseModel):
    reason: str = Field(default="", max_length=500)


class RefundDecideBody(BaseModel):
    action: str  # approve|reject
    approved_fen: int | None = None
    note: str = ""


class InvoicePatchBody(BaseModel):
    status: str  # issued|rejected
    note: str = ""


class HeartbeatBody(BaseModel):
    door_adapter: str = ""
    hot_persons: int = 0
    version: str = ""


class AlertAckBody(BaseModel):
    state: str  # acked|ignored|recovered
    note: str = ""
    reenable_sensor: str = ""  # pir|button|dht


class PageMeta(BaseModel):
    items: list
    total: int
    page: int
    page_size: int


class GrantMinutesBody(BaseModel):
    user_id: int
    minutes: int = Field(gt=0, le=100000)
    idempotency_key: str
    note: str = ""


class CouponCreateBody(BaseModel):
    title: str
    grant_mode: str = "code"  # code|register|calendar|invite
    code: str = ""
    product_id: int | None = None
    calendar_md: str = ""  # MM-DD，仅 calendar
    invite_reward_invitee: bool = False
    invitee_product_id: int | None = None
    is_demo: bool = False
    gift_minutes: int = Field(default=0, ge=0, le=100000)  # 遗留
    enabled: bool = True


class CouponPatchBody(BaseModel):
    title: str | None = None
    grant_mode: str | None = None
    code: str | None = None
    product_id: int | None = None
    calendar_md: str | None = None
    enabled: bool | None = None
    gift_minutes: int | None = Field(default=None, ge=0, le=100000)


class VoucherCreateBody(BaseModel):
    code: str
    minutes: int = Field(default=0, ge=0, le=100000)
    session: bool = False
    platform: str = "self"
    product_id: int | None = None
    grant_kind: str = "product"  # product|trial_once


class ProductCreateBody(BaseModel):
    kind: str  # session_pack|subscription|course_pack
    title: str = Field(min_length=1, max_length=64)
    price_fen: int = Field(ge=0, le=10_000_000)
    visit_count: int = Field(default=0, ge=0, le=10000)
    valid_days: int = Field(default=0, ge=0, le=3650)
    daily_visits: int = Field(default=0, ge=0, le=100)
    course_ids: list[int] | None = None
    store_ids: list[int] | None = None
    enabled: bool = True
    sort_order: int = 0


class ProductUpdateBody(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=64)
    price_fen: int | None = Field(default=None, ge=0, le=10_000_000)
    visit_count: int | None = Field(default=None, ge=0, le=10000)
    valid_days: int | None = Field(default=None, ge=0, le=3650)
    daily_visits: int | None = Field(default=None, ge=0, le=100)
    course_ids: list[int] | None = None
    store_ids: list[int] | None = None
    enabled: bool | None = None
    sort_order: int | None = None


class StoreCreateBody(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    address: str = ""
    address_short: str = ""
    latitude: float = 0
    longitude: float = 0
    service_qr_url: str = ""
    has_gate: bool = True
    has_inner: bool = True
    gate_tap: bool = True
    gate_sense: bool = False
    gate_op: str = "or"
    inner_tap: bool = False
    inner_sense: bool = True
    inner_op: str = "or"
    wifi_ssid: str = ""
    wifi_password: str = ""
    wifi_connect_enabled: bool = False
    service_phones: str = "[]"
    guide_body: str = "[]"
    emergency_phone: str = ""
    printer_enabled: bool = False
    enabled: bool = True
    sort_order: int = 0


class StoreUpdateBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    address: str | None = None
    address_short: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    service_qr_url: str | None = None
    has_gate: bool | None = None
    has_inner: bool | None = None
    gate_tap: bool | None = None
    gate_sense: bool | None = None
    gate_op: str | None = None
    inner_tap: bool | None = None
    inner_sense: bool | None = None
    inner_op: str | None = None
    wifi_ssid: str | None = None
    wifi_password: str | None = None
    wifi_connect_enabled: bool | None = None
    service_phones: str | None = None
    guide_body: str | None = None
    emergency_phone: str | None = None
    printer_enabled: bool | None = None
    enabled: bool | None = None
    sort_order: int | None = None
    # 写入店级 HMAC；传空字符串清除（回退全局密钥）
    hmac_secret: str | None = None


class DoorSightingBody(BaseModel):
    target: str = "gate"  # gate|inner
    user_id: int = Field(ge=1)



class ShopOrderBody(BaseModel):
    product_id: int
    idempotency_key: str = Field(min_length=8, max_length=64)


class PrintJobBody(BaseModel):
    booking_id: int


class EntitlementGrantBody(BaseModel):
    user_id: int
    product_id: int
    note: str = Field(default="", max_length=200)


class QuizSubmitBody(BaseModel):
    answers: dict[str, list[int]]  # question_id -> selected option indexes


class WrongNoteBody(BaseModel):
    note: str = Field(default="", max_length=500)


class ClassroomCheckInBody(BaseModel):
    booking_id: int | None = None
    store_id: int | None = None


class ClientEventBody(BaseModel):
    tab: str  # drill|room|mine
    event: str
    success: bool = False
    detail: str = Field(default="", max_length=512)
