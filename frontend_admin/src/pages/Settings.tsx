import { useEffect, useState } from 'react'
import { Button, PageHeader } from '@/components/ui'
import { api } from '@/lib/api'
import { AccessTab } from '@/pages/settings/AccessTab'
import { AvailabilityTab } from '@/pages/settings/AvailabilityTab'
import { BrandTab } from '@/pages/settings/BrandTab'
import { ClassroomTab } from '@/pages/settings/ClassroomTab'
import { CommerceTab } from '@/pages/settings/CommerceTab'
import { LimitsTab } from '@/pages/settings/LimitsTab'
import { NotifyTab } from '@/pages/settings/NotifyTab'
import { OverridesTab } from '@/pages/settings/OverridesTab'
import type { Settings, SettingsPatch } from '@/pages/settings/types'

type Tab = 'access' | 'availability' | 'limits' | 'notify' | 'brand' | 'overrides' | 'classroom' | 'commerce'

const tabs: { id: Tab; label: string }[] = [
  { id: 'access', label: '开门' },
  { id: 'availability', label: '可约时段' },
  { id: 'overrides', label: '停约日' },
  { id: 'limits', label: '预约规则' },
  { id: 'classroom', label: '教室功能' },
  { id: 'commerce', label: '交易退款' },
  { id: 'notify', label: '通知' },
  { id: 'brand', label: '品牌发票' },
]

export function SettingsPage() {
  const [s, setS] = useState<Settings | null>(null)
  const [tab, setTab] = useState<Tab>('access')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState('')

  useEffect(() => {
    api<Settings>('/api/admin/settings')
      .then(setS)
      .catch((e) => setError(e instanceof Error ? e.message : '加载失败'))
  }, [])

  const patch: SettingsPatch = (partial) => {
    setS((cur) => (cur ? { ...cur, ...partial } : cur))
  }

  async function save() {
    if (!s) return
    setSaving(true)
    setMsg('')
    try {
      const body = {
        button_open_enabled: s.button_open_enabled,
        face_auto_open: s.face_auto_open,
        require_face_to_open: s.require_face_to_open,
        grant_window_lead_sec: s.grant_window_lead_sec,
        open_minute_start: s.open_minute_start,
        open_minute_end: s.open_minute_end,
        weekday_mask: s.weekday_mask,
        slot_minutes: s.slot_minutes,
        min_notice_minutes: s.min_notice_minutes,
        max_advance_days: s.max_advance_days,
        buffer_minutes: s.buffer_minutes,
        max_bookings_per_day: s.max_bookings_per_day,
        cancel_min_notice_minutes: s.cancel_min_notice_minutes,
        booking_requires_confirm: s.booking_requires_confirm,
        allowed_durations: s.allowed_durations,
        notify_before_minutes: s.notify_before_minutes,
        wecom_notify_bookings: s.wecom_notify_bookings,
        wecom_webhook: s.wecom_webhook,
        display_name: s.display_name,
        welcome_message: s.welcome_message,
        invoice_title: s.invoice_title,
        invoice_tax_no: s.invoice_tax_no,
        emergency_phone: s.emergency_phone,
        default_shift_capacity: s.default_shift_capacity,
        pending_confirm_ttl_sec: s.pending_confirm_ttl_sec,
        rank_enabled: s.rank_enabled,
        points_enabled: s.points_enabled,
        points_per_hour: s.points_per_hour,
        guide_body: s.guide_body,
        refund_auto_enabled: s.refund_auto_enabled,
        refund_fee_percent: s.refund_fee_percent,
      }
      const updated = await api<Settings>('/api/admin/settings', {
        method: 'PATCH',
        body: JSON.stringify(body),
      })
      setS(updated)
      setMsg('已保存')
    } catch (e) {
      setMsg(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  if (error) return <p className="text-red-600">{error}</p>
  if (!s) return <p className="text-[var(--muted)] animate-fade">加载中…</p>

  return (
    <div className="space-y-5">
      <PageHeader
        title="系统设置"
        description="管理端开关见 START.sh 运维菜单；管理员/店长/运维开启时段在 config.yaml 的 staff_access_windows。"
        actions={
          <Button disabled={saving} onClick={() => void save()}>
            {saving ? '保存中…' : '保存全部'}
          </Button>
        }
      />
      {msg ? <p className="text-sm text-[var(--muted)] animate-fade">{msg}</p> : null}

      <div className="flex flex-wrap gap-2 animate-rise">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-full px-4 py-1.5 text-sm transition ${
              tab === t.id
                ? 'bg-[var(--primary)] text-white shadow'
                : 'bg-white/70 text-[var(--muted)] hover:bg-[var(--primary-soft)]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'access' ? <AccessTab s={s} patch={patch} /> : null}
      {tab === 'availability' ? <AvailabilityTab s={s} patch={patch} /> : null}
      {tab === 'overrides' ? <OverridesTab /> : null}
      {tab === 'limits' ? <LimitsTab s={s} patch={patch} /> : null}
      {tab === 'classroom' ? <ClassroomTab s={s} patch={patch} /> : null}
      {tab === 'commerce' ? <CommerceTab s={s} patch={patch} /> : null}
      {tab === 'notify' ? <NotifyTab s={s} patch={patch} /> : null}
      {tab === 'brand' ? <BrandTab s={s} patch={patch} /> : null}
    </div>
  )
}
