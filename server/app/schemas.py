from __future__ import annotations

from pydantic import BaseModel, Field


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class WechatLoginBody(BaseModel):
    code: str


class RefreshBody(BaseModel):
    refresh_token: str


class BookingCreate(BaseModel):
    room_id: int = 1
    start_ts: float
    end_ts: float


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


class SiteSettingsOut(BaseModel):
    button_open_enabled: bool
    face_auto_open: bool
    require_face_to_open: bool
    grant_window_lead_sec: int
    open_minute_start: int
    open_minute_end: int
    updated_at: float = 0


class SiteSettingsUpdateBody(BaseModel):
    button_open_enabled: bool | None = None
    face_auto_open: bool | None = None
    require_face_to_open: bool | None = None
    grant_window_lead_sec: int | None = Field(default=None, ge=0, le=7200)
    open_minute_start: int | None = Field(default=None, ge=0, le=1440)
    open_minute_end: int | None = Field(default=None, ge=0, le=1440)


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
    code: str
    title: str
    gift_minutes: int = Field(ge=0, le=100000)
    enabled: bool = True


class VoucherCreateBody(BaseModel):
    code: str
    minutes: int = Field(ge=0, le=100000)
    session: bool = False
    platform: str = "self"
