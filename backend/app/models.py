from __future__ import annotations

import time
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    openid: str = Field(index=True, unique=True)
    nickname: str = ""
    avatar_url: str = ""
    phone: str = ""  # 保留字段；登录不再采集手机号
    face_status: str = "none"  # none|pending|accepted|verified|rejected
    is_staff_cloud: bool = False
    invite_code: str = Field(default="", index=True)  # 每人唯一分享码
    invited_by_user_id: Optional[int] = Field(default=None, index=True)
    created_at: float = Field(default_factory=time.time)


class Room(SQLModel, table=True):
    """教室硬件态。一门店绑定一间 Room。"""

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


class Store(SQLModel, table=True):
    """一门店一教室。id 与老师侧 school_id 对齐。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = "消防教室"
    room_id: int = Field(default=1, index=True)
    address: str = ""
    address_short: str = ""
    latitude: float = 0.0
    longitude: float = 0.0
    service_qr_url: str = ""
    has_gate: bool = True
    has_inner: bool = True
    # 每扇门原子开门：点按 / 识别；两项都开时 op=or|and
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
    # 空则内部接口用全局 hmac_cloud_secret；非空则该店总控必须用本密钥
    hmac_secret: str = ""
    enabled: bool = True
    sort_order: int = 0
    created_at: float = Field(default_factory=time.time)


class DoorSighting(SQLModel, table=True):
    """门口识别目击：AND 模式点按前须有短时目击（TTL 由业务层判断）。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    store_id: int = Field(index=True)
    target: str = Field(default="gate", index=True)  # gate|inner
    user_id: int = Field(index=True)
    seen_at: float = Field(default_factory=time.time, index=True)


class Booking(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    room_id: int = Field(index=True)
    start_ts: float = Field(index=True)
    end_ts: float = Field(index=True)
    status: str = Field(default="pending_pay", index=True)  # pending_pay|pending_confirm|booked|active|done|cancelled
    order_id: str = Field(default="", index=True)
    minutes: int = 0
    # entitlement|legacy_minutes；新单走权益，旧分钟单仍可取消释放
    pay_kind: str = Field(default="legacy_minutes", index=True)
    entitlement_id: Optional[int] = Field(default=None, index=True)
    visit_window_id: Optional[int] = Field(default=None, index=True)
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
    """活动（对外称 Campaign）：券码/注册/节日/邀请赠送；折扣与排行占位。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(default="", index=True)
    title: str
    gift_minutes: int = 0  # 遗留
    product_id: Optional[int] = Field(default=None, index=True)
    # code|register|calendar|invite；预留 discount|rank_reward
    grant_mode: str = Field(default="code", index=True)
    calendar_md: str = ""
    last_granted_day: str = ""
    # invite：是否同时发给被邀请人（邀请人始终按 product_id 发）
    invite_reward_invitee: bool = False
    invitee_product_id: Optional[int] = Field(default=None, index=True)
    is_demo: bool = False
    enabled: bool = True


class InviteEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    inviter_user_id: int = Field(index=True)
    invitee_user_id: int = Field(index=True, unique=True)
    invite_code: str = ""
    inviter_rewarded: bool = False
    invitee_rewarded: bool = False
    created_at: float = Field(default_factory=time.time, index=True)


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
    status: str = Field(default="unused", index=True)  # unused|used|voided
    minutes: int = 0  # 遗留：旧券加分钟；新券用 product_id
    session: bool = False
    product_id: Optional[int] = Field(default=None, index=True)
    grant_kind: str = Field(default="product")  # product|trial_once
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
    store_id: int = Field(default=1, index=True)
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
    target: str = Field(default="gate", index=True)  # gate|inner；缺省大门
    status: str = Field(default="pending", index=True)  # pending|consumed|expired|cancelled
    result: str = ""  # opened|denied|unknown（consume 后）
    command_id: str = ""
    passage_people: int = 0
    passage_strangers: int = 0
    created_at: float = Field(default_factory=time.time, index=True)
    consumed_at: float = 0.0



class SiteSettings(SQLModel, table=True):
    """单行站点配置：开门 + Cal 风格预约规则 + 品牌。id 固定为 1。"""

    id: Optional[int] = Field(default=1, primary_key=True)
    button_open_enabled: bool = True
    face_auto_open: bool = True
    require_face_to_open: bool = False
    pir_assist_enabled: bool = True
    button_assist_enabled: bool = True
    grant_window_lead_sec: int = 600
    open_minute_start: int = 0
    open_minute_end: int = 1440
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
    # —— 教室增值功能 ——
    wifi_ssid: str = ""
    wifi_password: str = ""
    wifi_connect_enabled: bool = False
    service_phones: str = "[]"  # JSON [{label, phone}]
    printer_enabled: bool = False
    rank_enabled: bool = True
    points_enabled: bool = True
    points_per_hour: int = 1
    session_valid_hours: int = 0  # 0 = 用到当天结束
    address: str = ""
    address_short: str = ""
    latitude: float = 0.0  # gcj02
    longitude: float = 0.0
    service_qr_url: str = ""
    guide_body: str = (
        '[{"title":"预约","body":"选择日期与时段后提交。有订阅优先用订阅；否则扣 1 次次卡。"},'
        '{"title":"开门","body":"大门在首页点开。里门默认识别刷脸后开。"},'
        '{"title":"Wi-Fi","body":"到店后打开「我的 → Wi-Fi」查看名称与密码，或一键连接。"},'
        '{"title":"人脸与验券","body":"人脸只用于门禁。内部券在「验券」输入码核销后获得次卡或订阅。"},'
        '{"title":"附近餐厅","body":"出教室沿路边走约 3 分钟，可见多家快餐与简餐。","image_url":"","latitude":0,"longitude":0,"location_name":""},'
        '{"title":"超市","body":"步行约 5 分钟到便利店/超市，可买水和简单午餐。","image_url":"","latitude":0,"longitude":0,"location_name":""},'
        '{"title":"停车场","body":"门店旁有地面停车位，满位请停路边划线位。","image_url":"","latitude":0,"longitude":0,"location_name":""}]'
    )
    features_version: int = 1
    # 营业 / 退款
    refund_auto_enabled: bool = True
    refund_fee_percent: float = 0.0  # 0–100
    updated_at: float = Field(default_factory=time.time)


class Product(SQLModel, table=True):
    """次卡 / 订阅 / 课程套餐。一次购买成单，不进分钟钱包。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str = Field(index=True)  # session_pack|subscription|course_pack
    title: str
    price_fen: int = 0
    visit_count: int = 0  # 次卡次数
    valid_days: int = 0  # 订阅 / 课程套餐天数
    daily_visits: int = 0  # 订阅每日次数；0=当天不限次
    course_ids: str = "[]"  # JSON int[]；空数组=全部课程（仅 course_pack）
    store_ids: str = "[]"  # JSON int[]；空=全部门店可用
    enabled: bool = True
    is_demo: bool = False
    sort_order: int = 0
    created_at: float = Field(default_factory=time.time)


class ProductOrder(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    product_id: int = Field(index=True)
    amount_fen: int = 0
    refunded_fen: int = 0
    status: str = Field(default="pending_pay", index=True)
    # pending_pay|paid|cancelled|voided|refunding|refunded|partial_refunded
    pay_status: str = Field(default="unpaid", index=True)
    # unpaid|paying|paid|closed|refunding|refunded|partial_refunded
    idempotency_key: str = Field(index=True, unique=True)
    source: str = "shop"  # shop|admin|campaign|voucher(历史)
    voucher_id: Optional[int] = None
    snapshot_json: str = "{}"
    wx_out_trade_no: str = Field(default="", index=True)
    wx_transaction_id: str = ""
    entitlement_granted: bool = False
    created_at: float = Field(default_factory=time.time, index=True)
    paid_at: float = 0.0
    closed_at: float = 0.0


class PaymentAttempt(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(index=True)
    out_trade_no: str = Field(index=True, unique=True)
    prepay_id: str = ""
    status: str = Field(default="created", index=True)  # created|prepay|paid|failed|closed
    channel: str = "wechat"  # wechat|simulate
    error: str = ""
    created_at: float = Field(default_factory=time.time, index=True)
    updated_at: float = Field(default_factory=time.time)


class RefundRequest(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(index=True)
    user_id: int = Field(index=True)
    reason: str = ""
    requested_fen: int = 0
    approved_fen: int = 0
    fee_rate_bp: int = 0  # 基点，100=1%
    status: str = Field(default="requested", index=True)
    # requested|approved|rejected|refunding|refunded|failed
    mode: str = "auto"  # auto|manual
    staff_note: str = ""
    staff_actor: str = ""
    out_refund_no: str = Field(default="", index=True)
    wx_refund_id: str = ""
    error: str = ""
    created_at: float = Field(default_factory=time.time, index=True)
    updated_at: float = Field(default_factory=time.time)


class Entitlement(SQLModel, table=True):
    """用户权益：次卡剩余次数、订阅到期、或课程套餐到期。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    product_id: int = Field(index=True)
    order_id: int = Field(index=True)
    kind: str = Field(index=True)  # session_pack|subscription|course_pack
    remaining: int = 0
    expire_ts: float = 0.0  # 订阅/课程套餐到期；次卡包本身无硬到期
    used_on_day: str = ""  # YYYY-MM-DD 订阅当日已用计数的日期
    used_today: int = 0
    status: str = Field(default="active", index=True)  # active|exhausted|expired|voided
    created_at: float = Field(default_factory=time.time, index=True)


class Course(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    cover_url: str = ""
    sort_order: int = 0
    enabled: bool = True
    created_at: float = Field(default_factory=time.time)


class CourseMaterial(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    course_id: int = Field(index=True)
    title: str
    kind: str = Field(index=True)  # pdf|word|ppt|images
    file_url: str = ""
    image_urls: str = "[]"  # JSON list
    require_pack: bool = False
    sort_order: int = 0
    enabled: bool = True
    created_at: float = Field(default_factory=time.time)


class Quiz(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    course_id: Optional[int] = Field(default=None, index=True)
    require_pack: bool = False
    enabled: bool = True
    sort_order: int = 0
    created_at: float = Field(default_factory=time.time)


class QuizQuestion(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    quiz_id: int = Field(index=True)
    kind: str = Field(index=True)  # single|multi|judge
    stem: str
    options: str = "[]"  # JSON list of strings
    answer: str = "[]"  # JSON：单选/判断为 [idx]；多选为 [idx,...]
    sort_order: int = 0


class QuizAttempt(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    quiz_id: int = Field(index=True)
    score: int = 0
    total: int = 0
    detail: str = "[]"
    created_at: float = Field(default_factory=time.time, index=True)


class WrongAnnotation(SQLModel, table=True):
    """错题批注：挂在题目上，不做独立备忘录。"""

    __table_args__ = (UniqueConstraint("user_id", "question_id", name="uq_wrong_note"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    question_id: int = Field(index=True)
    note: str = ""
    updated_at: float = Field(default_factory=time.time)


class ClientEvent(SQLModel, table=True):
    """小程序北极星事件：格子 + 事件名 + 是否成交。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(default=0, index=True)
    tab: str = Field(index=True)  # drill|room|mine
    event: str = Field(index=True)
    success: bool = False
    detail: str = ""
    created_at: float = Field(default_factory=time.time, index=True)


class VisitWindow(SQLModel, table=True):
    """次卡用一次后打开的当次有效窗口。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    entitlement_id: int = Field(index=True)
    booking_id: Optional[int] = Field(default=None, index=True)
    start_ts: float
    end_ts: float
    created_at: float = Field(default_factory=time.time)


class Attendance(SQLModel, table=True):
    """到场分钟：开门到预约结束，封顶预约时长。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    booking_id: int = Field(index=True, unique=True)
    grant_id: str = Field(default="", index=True)
    started_at: float = 0.0
    ended_at: float = 0.0
    minutes: int = 0
    settled: bool = Field(default=False, index=True)
    created_at: float = Field(default_factory=time.time, index=True)


class PointAccount(SQLModel, table=True):
    user_id: int = Field(primary_key=True)
    balance: int = 0


class PointEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    delta: int
    minutes: int = 0
    booking_id: Optional[int] = Field(default=None, index=True)
    idempotency_key: str = Field(index=True, unique=True)
    created_at: float = Field(default_factory=time.time, index=True)


class PrintJob(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    booking_id: int = Field(index=True)
    user_id: int = Field(index=True)
    store_id: int = Field(default=1, index=True)
    payload: str = "{}"
    status: str = Field(default="pending", index=True)  # pending|consumed|failed
    created_at: float = Field(default_factory=time.time, index=True)
    consumed_at: float = 0.0


class Teacher(SQLModel, table=True):
    """全局教师身份（按手机号一份）；店关系见 TeacherStoreBind。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(default=1, index=True)  # 兼容旧数据；授权以 Bind 为准
    phone: str = Field(default="", index=True)  # 与 StaffAccount 一对一
    name: str = Field(index=True)
    title: str = ""
    avatar_url: str = ""
    kind: str = Field(default="resident", index=True)  # resident|guest
    bio: str = ""
    subjects: str = ""  # 科目短文
    grade: str = Field(default="讲师", index=True)  # 助教|讲师|高级
    status: str = Field(default="active", index=True)  # invited|active|disabled
    featured: bool = False
    enabled: bool = True
    created_at: float = Field(default_factory=time.time)


class TeacherShift(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(default=1, index=True)
    teacher_id: int = Field(index=True)
    room_id: int = Field(default=1, index=True)
    start_ts: float = Field(index=True)
    end_ts: float = Field(index=True)
    capacity: int = 12
    created_at: float = Field(default_factory=time.time)


class TeacherPresence(SQLModel, table=True):
    teacher_id: int = Field(primary_key=True)
    school_id: int = Field(default=1, index=True)
    on_site: bool = False
    since_ts: float = 0.0


class NotifyOutbox(SQLModel, table=True):
    """微信订阅消息出站；唯一键防重复入站。"""

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "template_key",
            "ref_type",
            "ref_id",
            name="uq_notify_outbox_dedupe",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(default=1, index=True)
    user_id: int = Field(index=True)
    template_key: str = Field(index=True)  # booking_confirm|class_soon
    ref_type: str = Field(default="booking", index=True)
    ref_id: str = Field(default="", index=True)
    payload: str = "{}"
    status: str = Field(default="queued", index=True)  # queued|sent|skipped
    created_at: float = Field(default_factory=time.time, index=True)



class DateOverride(SQLModel, table=True):
    """停约日 / 单日时段覆盖（Cal date override）。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    day: str = Field(index=True)  # YYYY-MM-DD Asia/Shanghai
    closed_all_day: bool = True
    open_minute_start: int = 0
    open_minute_end: int = 1440
    note: str = ""
    created_at: float = Field(default_factory=time.time)


class InvoiceRequest(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: str = Field(index=True)  # 兼容：booking.order_id 或 product_order id 字符串
    ref_type: str = Field(default="booking", index=True)  # booking|product_order
    ref_id: str = Field(default="", index=True)
    user_id: int = Field(index=True)
    title: str = ""
    tax_no: str = ""
    email: str = ""
    status: str = Field(default="requested", index=True)  # requested|issued|rejected
    note: str = ""
    created_at: float = Field(default_factory=time.time, index=True)
    updated_at: float = Field(default_factory=time.time)


class CenterHeartbeat(SQLModel, table=True):
    """总控心跳：主键 = store_id（每店一行，互不覆盖）。"""

    id: Optional[int] = Field(default=1, primary_key=True)  # store_id
    ts: float = 0.0
    door_adapter: str = ""
    hot_persons: int = 0
    version: str = ""


class StaffAccount(SQLModel, table=True):
    """店员身份：管理员录入手机号；首次微信登录再绑 openid。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    openid: Optional[str] = Field(default=None, index=True, unique=True)
    phone: str = Field(index=True, unique=True)
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)


class StaffStoreRole(SQLModel, table=True):
    """店长/运维按店许可；同一账号同一店唯一角色。"""

    __table_args__ = (UniqueConstraint("account_id", "store_id", name="uq_staff_store"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    account_id: int = Field(index=True)
    store_id: int = Field(index=True)
    role: str = Field(index=True)  # manager|ops
    created_at: float = Field(default_factory=time.time)


class StaffLoginTicket(SQLModel, table=True):
    """管理后台扫码登录票据。"""

    id: str = Field(primary_key=True)
    status: str = Field(default="pending", index=True)  # pending|done|expired
    access_token: str = ""
    actor: str = ""
    created_at: float = Field(default_factory=time.time)
    expires_at: float = Field(index=True)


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


class StaffSession(SQLModel, table=True):
    """管理端会话：可撤销；敏感运维可踢下线。"""

    jti: str = Field(primary_key=True)
    account_id: Optional[int] = Field(default=None, index=True)
    actor: str = Field(default="", index=True)
    role_key: str = Field(default="ops", index=True)
    created_at: float = Field(default_factory=time.time, index=True)
    expires_at: float = Field(index=True)
    revoked: bool = Field(default=False, index=True)
    user_agent: str = ""
    ip: str = ""
    last_seen_at: float = Field(default_factory=time.time)


class StaffPrivateNote(SQLModel, table=True):
    """店员私人备注：仅作者本人可见。"""

    __table_args__ = (
        UniqueConstraint("author_key", "subject_type", "subject_id", name="uq_staff_private_note"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    author_key: str = Field(index=True)  # phone / openid / legacy:username
    subject_type: str = Field(index=True)  # user|teacher|staff
    subject_id: int = Field(index=True)
    body: str = ""
    updated_at: float = Field(default_factory=time.time)


class StaffPersonalTag(SQLModel, table=True):
    """店员个人标签定义：仅作者可见。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    author_key: str = Field(index=True)
    label: str = Field(max_length=24)
    color: str = Field(default="#1a6b5c", max_length=16)
    created_at: float = Field(default_factory=time.time)


class StaffPersonalTagLink(SQLModel, table=True):
    """个人标签挂到业务对象上。"""

    __table_args__ = (
        UniqueConstraint(
            "author_key",
            "tag_id",
            "subject_type",
            "subject_id",
            name="uq_staff_personal_tag_link",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    author_key: str = Field(index=True)
    tag_id: int = Field(index=True)
    subject_type: str = Field(index=True)  # user|teacher|staff|order|product|campaign|invoice|store
    subject_id: int = Field(index=True)
    created_at: float = Field(default_factory=time.time)


class SensorAlert(SQLModel, table=True):
    """总控推送的传感器/辅助感知告警；店员确认后由总控回拉。"""

    alert_id: str = Field(primary_key=True)
    code: str = Field(index=True)
    severity: str = "warning"  # warning|critical
    source: str = "center"
    sensor: str = ""
    summary: str = ""
    state: str = Field(default="open", index=True)  # open|suppressed|acked|ignored|recovered
    handled_by: str = "center"  # center|admin
    detail_json: str = "{}"
    note: str = ""
    reenable_sensor: str = ""  # 店员点重新启用时写入，总控拉回后清空
    ack_pending_pull: bool = Field(default=False, index=True)
    created_at: float = Field(default_factory=time.time, index=True)
    updated_at: float = Field(default_factory=time.time)


class TeacherStoreBind(SQLModel, table=True):
    """店长把教师加到本店；无绑定则不能对该店约课/发课件。"""

    __table_args__ = (UniqueConstraint("teacher_id", "store_id", name="uq_teacher_store_bind"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    teacher_id: int = Field(index=True)
    store_id: int = Field(index=True)
    created_at: float = Field(default_factory=time.time)


class TeacherStoreFavorite(SQLModel, table=True):
    """教师个人置顶已绑定门店；不授权。"""

    __table_args__ = (UniqueConstraint("teacher_id", "store_id", name="uq_teacher_store_fav"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    teacher_id: int = Field(index=True)
    store_id: int = Field(index=True)
    created_at: float = Field(default_factory=time.time)


class CourseSession(SQLModel, table=True):
    """约课：教师申请 → 店长确认 → 学员报名。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    teacher_id: int = Field(index=True)
    store_id: int = Field(index=True)
    room_id: int = Field(index=True)
    start_ts: float = Field(index=True)
    end_ts: float = Field(index=True)
    mode: str = Field(default="scheduled", index=True)  # quorum|scheduled
    capacity: int = 12
    min_enroll: int = 1  # quorum 最少人数
    quorum_deadline_ts: float = 0.0  # quorum 成团截止
    free_visit: bool = False  # 店长标免次
    status: str = Field(default="pending", index=True)  # pending|open|confirmed|cancelled|done
    title: str = ""
    created_at: float = Field(default_factory=time.time, index=True)


class CourseEnrollment(SQLModel, table=True):
    """学员报名约课；同一学员同一课次唯一。"""

    __table_args__ = (UniqueConstraint("session_id", "user_id", name="uq_course_enroll"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(index=True)
    user_id: int = Field(index=True)
    entitlement_id: Optional[int] = Field(default=None, index=True)
    free_visit: bool = False
    status: str = Field(default="enrolled", index=True)  # enrolled|cancelled|refunded
    created_at: float = Field(default_factory=time.time, index=True)


class ChatThread(SQLModel, table=True):
    """客服 / 师生对话线程。"""

    __table_args__ = (
        UniqueConstraint("kind", "user_id", "peer_id", name="uq_chat_thread_peer"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str = Field(index=True)  # store_cs|teacher
    user_id: int = Field(index=True)  # 学员
    peer_id: int = Field(index=True)  # store_id 或 teacher_id
    last_message_at: float = Field(default=0.0, index=True)
    created_at: float = Field(default_factory=time.time)


class ChatMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    thread_id: int = Field(index=True)
    sender_role: str = Field(index=True)  # user|staff|teacher|system
    sender_id: int = Field(default=0, index=True)
    body: str = ""
    meta_json: str = "{}"  # 时段申请等
    created_at: float = Field(default_factory=time.time, index=True)


class VisitPermitLog(SQLModel, table=True):
    """店员确认到店：扣次或免次后写 Grant 的审计。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    store_id: int = Field(index=True)
    user_id: int = Field(index=True)
    staff_actor: str = ""
    free_visit: bool = False
    reason: str = ""
    entitlement_id: Optional[int] = Field(default=None, index=True)
    grant_id: str = Field(default="", index=True)
    window_start: float = 0.0
    window_end: float = 0.0
    created_at: float = Field(default_factory=time.time, index=True)


class Handout(SQLModel, table=True):
    """教师课件（多份）；不属于门店教材库。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    teacher_id: int = Field(index=True)
    title: str = Field(index=True)
    retain_until: float = Field(default=0.0, index=True)  # 0 = 长期
    created_at: float = Field(default_factory=time.time, index=True)
    updated_at: float = Field(default_factory=time.time, index=True)


class HandoutBlock(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    handout_id: int = Field(index=True)
    kind: str = Field(index=True)  # file|text|image
    text_body: str = ""
    file_key: str = ""  # handouts/{teacher_id}/{sha256}
    file_name: str = ""
    mime: str = ""
    sha256: str = Field(default="", index=True)
    sort_order: int = 0
    created_at: float = Field(default_factory=time.time)


class HandoutPublish(SQLModel, table=True):
    """课件在某店某时段的可见发布。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    handout_id: int = Field(index=True)
    store_id: int = Field(index=True)
    start_ts: float = Field(index=True)
    end_ts: float = Field(index=True)
    visibility: str = Field(index=True)  # lobby|onsite|qr
    qr_token: str = Field(default="", index=True)
    created_at: float = Field(default_factory=time.time)


class HandoutFavorite(SQLModel, table=True):
    """学员或教师星标课件。"""

    __table_args__ = (
        UniqueConstraint("owner_kind", "owner_id", "handout_id", name="uq_handout_fav"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    owner_kind: str = Field(index=True)  # user|teacher
    owner_id: int = Field(index=True)
    handout_id: int = Field(index=True)
    created_at: float = Field(default_factory=time.time)
