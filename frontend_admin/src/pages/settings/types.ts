export type Settings = {
  /** @deprecated 权威在门店 door_policy；接口仍回显兼容 */
  button_open_enabled?: boolean
  face_auto_open?: boolean
  require_face_to_open?: boolean
  grant_window_lead_sec: number
  open_minute_start: number
  open_minute_end: number
  weekday_mask: number
  slot_minutes: number
  min_notice_minutes: number
  max_advance_days: number
  buffer_minutes: number
  max_bookings_per_day: number
  cancel_min_notice_minutes: number
  booking_requires_confirm: boolean
  allowed_durations: string
  notify_before_minutes: number
  wecom_notify_bookings: boolean
  wecom_webhook: string
  display_name: string
  welcome_message: string
  invoice_title: string
  invoice_tax_no: string
  emergency_phone: string
  default_shift_capacity: number
  pending_confirm_ttl_sec: number
  wifi_ssid: string
  wifi_password: string
  wifi_connect_enabled: boolean
  service_phones: string
  printer_enabled: boolean
  rank_enabled: boolean
  points_enabled: boolean
  points_per_hour: number
  session_valid_hours: number
  address: string
  address_short: string
  latitude: number
  longitude: number
  service_qr_url: string
  guide_body: string
  features_version: number
  refund_auto_enabled: boolean
  refund_fee_percent: number
  /** 只读：服务端模拟支付 */
  pay_simulate: boolean
  /** 只读：微信支付是否已配置 */
  pay_configured: boolean
  updated_at: number
}

export type SettingsPatch = (partial: Partial<Settings>) => void
