import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { Button, FieldLabel, Input, PageHeader, Section, Toggle } from '@/components/ui'

type Settings = {
  button_open_enabled: boolean
  face_auto_open: boolean
  require_face_to_open: boolean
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
  display_name: string
  welcome_message: string
  invoice_title: string
  invoice_tax_no: string
  updated_at: number
}

const WEEKDAYS = [
  { bit: 0, label: '一' },
  { bit: 1, label: '二' },
  { bit: 2, label: '三' },
  { bit: 3, label: '四' },
  { bit: 4, label: '五' },
  { bit: 5, label: '六' },
  { bit: 6, label: '日' },
]

type Tab = 'access' | 'availability' | 'limits' | 'notify' | 'brand'

function minutesToHm(m: number) {
  const h = Math.floor(m / 60)
  const min = m % 60
  return `${String(h).padStart(2, '0')}:${String(min).padStart(2, '0')}`
}

function hmToMinutes(v: string) {
  const [h, m] = v.split(':').map(Number)
  if (Number.isNaN(h) || Number.isNaN(m)) return 0
  return Math.min(1440, Math.max(0, h * 60 + m))
}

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

  async function save() {
    if (!s) return
    setSaving(true)
    setMsg('')
    try {
      const { updated_at: _, ...body } = s
      const updated = await api<Settings>('/api/admin/settings', {
        method: 'PATCH',
        body: JSON.stringify(body),
      })
      setS(updated)
      setMsg('已保存 · 总控约 30 秒同步开门策略')
    } catch (e) {
      setMsg(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  if (error) return <p className="text-red-600">{error}</p>
  if (!s) return <p className="text-[var(--muted)] animate-fade">加载中…</p>

  const tabs: { id: Tab; label: string }[] = [
    { id: 'access', label: '开门' },
    { id: 'availability', label: '可约时段' },
    { id: 'limits', label: '预约规则' },
    { id: 'notify', label: '通知' },
    { id: 'brand', label: '品牌发票' },
  ]

  return (
    <div className="space-y-5">
      <PageHeader
        title="系统设置"
        description="对齐 Cal.com 的可约性与限制思路：开放日、提前量、缓冲、取消规则、确认流；再叠加本店门禁策略。"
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

      {tab === 'access' ? (
        <Section title="开门策略" description="人脸是预约窗口内的可选便利；按钮开门默认不强制人脸。">
          <ToggleRow
            label="小程序按钮开门"
            hint="有效授权窗口内点击即可请求开里门"
            checked={s.button_open_enabled}
            onChange={(v) => setS({ ...s, button_open_enabled: v })}
          />
          <ToggleRow
            label="人脸自动开门"
            hint="识别到已录入人脸且有有效授权时自动脉冲"
            checked={s.face_auto_open}
            onChange={(v) => setS({ ...s, face_auto_open: v })}
          />
          <ToggleRow
            label="必须录入人脸才能按钮开门"
            hint="关闭时人脸仅为便利项"
            checked={s.require_face_to_open}
            onChange={(v) => setS({ ...s, require_face_to_open: v })}
          />
          <div>
            <FieldLabel>提前开门（秒）</FieldLabel>
            <Input
              type="number"
              min={0}
              max={7200}
              value={s.grant_window_lead_sec}
              onChange={(e) => setS({ ...s, grant_window_lead_sec: Number(e.target.value) || 0 })}
            />
          </div>
        </Section>
      ) : null}

      {tab === 'availability' ? (
        <Section title="可约时段" description="类似 Cal Availability：星期 + 每日开放小时。">
          <div>
            <FieldLabel>开放星期</FieldLabel>
            <div className="flex flex-wrap gap-2">
              {WEEKDAYS.map((d) => {
                const on = Boolean(s.weekday_mask & (1 << d.bit))
                return (
                  <button
                    key={d.bit}
                    type="button"
                    className={`h-10 w-10 rounded-full text-sm transition ${
                      on ? 'bg-[var(--primary)] text-white' : 'bg-slate-100 text-[var(--muted)]'
                    }`}
                    onClick={() =>
                      setS({
                        ...s,
                        weekday_mask: on ? s.weekday_mask & ~(1 << d.bit) : s.weekday_mask | (1 << d.bit),
                      })
                    }
                  >
                    {d.label}
                  </button>
                )
              })}
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel>每日开始</FieldLabel>
              <Input
                type="time"
                value={minutesToHm(s.open_minute_start)}
                onChange={(e) => setS({ ...s, open_minute_start: hmToMinutes(e.target.value) })}
              />
            </div>
            <div>
              <FieldLabel>每日结束</FieldLabel>
              <Input
                type="time"
                value={s.open_minute_end >= 1440 ? '23:59' : minutesToHm(s.open_minute_end)}
                onChange={(e) => {
                  const m = hmToMinutes(e.target.value)
                  setS({ ...s, open_minute_end: m === 23 * 60 + 59 ? 1440 : m })
                }}
              />
            </div>
          </div>
        </Section>
      ) : null}

      {tab === 'limits' ? (
        <Section title="预约规则" description="提前量、缓冲、上限、确认流 —— 对齐 Cal buffers & limits。">
          <div className="grid gap-4 sm:grid-cols-2">
            <NumField label="时段粒度（分钟）" value={s.slot_minutes} onChange={(v) => setS({ ...s, slot_minutes: v })} />
            <NumField label="最少提前预约（分钟）" value={s.min_notice_minutes} onChange={(v) => setS({ ...s, min_notice_minutes: v })} />
            <NumField label="最多提前天数" value={s.max_advance_days} onChange={(v) => setS({ ...s, max_advance_days: v })} />
            <NumField label="场次缓冲（分钟）" value={s.buffer_minutes} onChange={(v) => setS({ ...s, buffer_minutes: v })} />
            <NumField label="每日预约上限（0=不限）" value={s.max_bookings_per_day} onChange={(v) => setS({ ...s, max_bookings_per_day: v })} />
            <NumField label="取消最少提前（分钟）" value={s.cancel_min_notice_minutes} onChange={(v) => setS({ ...s, cancel_min_notice_minutes: v })} />
          </div>
          <div>
            <FieldLabel>可选时长（分钟，逗号分隔）</FieldLabel>
            <Input
              value={s.allowed_durations}
              onChange={(e) => setS({ ...s, allowed_durations: e.target.value })}
              placeholder="30,60,90,120"
            />
          </div>
          <ToggleRow
            label="预约需店员确认"
            hint="开启后新单进入 pending_confirm，确认后才发授权"
            checked={s.booking_requires_confirm}
            onChange={(v) => setS({ ...s, booking_requires_confirm: v })}
          />
        </Section>
      ) : null}

      {tab === 'notify' ? (
        <Section title="通知" description="提醒与企业微信开关；实际推送由总控/监控执行。">
          <NumField
            label="开课前提醒（分钟）"
            value={s.notify_before_minutes}
            onChange={(v) => setS({ ...s, notify_before_minutes: v })}
          />
          <ToggleRow
            label="预约变动企业微信通知"
            hint="需总控已配置 webhook"
            checked={s.wecom_notify_bookings}
            onChange={(v) => setS({ ...s, wecom_notify_bookings: v })}
          />
        </Section>
      ) : null}

      {tab === 'brand' ? (
        <Section title="品牌与发票" description="小程序展示文案与开票信息（占位，后续对接开票通道）。">
          <div>
            <FieldLabel>显示名称</FieldLabel>
            <Input value={s.display_name} onChange={(e) => setS({ ...s, display_name: e.target.value })} />
          </div>
          <div>
            <FieldLabel>欢迎语</FieldLabel>
            <Input value={s.welcome_message} onChange={(e) => setS({ ...s, welcome_message: e.target.value })} />
          </div>
          <div>
            <FieldLabel>发票抬头</FieldLabel>
            <Input value={s.invoice_title} onChange={(e) => setS({ ...s, invoice_title: e.target.value })} />
          </div>
          <div>
            <FieldLabel>税号</FieldLabel>
            <Input value={s.invoice_tax_no} onChange={(e) => setS({ ...s, invoice_tax_no: e.target.value })} />
          </div>
        </Section>
      ) : null}
    </div>
  )
}

function ToggleRow({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string
  hint: string
  checked: boolean
  onChange: (v: boolean) => void
}) {
  return (
    <label className="flex items-center justify-between gap-4 text-sm">
      <span>
        {label}
        <span className="mt-0.5 block text-[var(--muted)]">{hint}</span>
      </span>
      <Toggle checked={checked} onCheckedChange={onChange} />
    </label>
  )
}

function NumField({
  label,
  value,
  onChange,
}: {
  label: string
  value: number
  onChange: (v: number) => void
}) {
  return (
    <div>
      <FieldLabel>{label}</FieldLabel>
      <Input type="number" value={value} onChange={(e) => onChange(Number(e.target.value) || 0)} />
    </div>
  )
}
