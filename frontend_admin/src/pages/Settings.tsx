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
  updated_at: number
}

type DateOverride = {
  id?: number
  day: string
  closed_all_day: boolean
  open_minute_start: number
  open_minute_end: number
  note: string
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

type Tab = 'access' | 'availability' | 'limits' | 'notify' | 'brand' | 'overrides' | 'classroom'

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
  const [overrides, setOverrides] = useState<DateOverride[]>([])
  const [ovDay, setOvDay] = useState('')
  const [ovNote, setOvNote] = useState('')

  useEffect(() => {
    api<Settings>('/api/admin/settings')
      .then(setS)
      .catch((e) => setError(e instanceof Error ? e.message : '加载失败'))
    api<{ items: DateOverride[] }>('/api/admin/date-overrides')
      .then((d) => setOverrides(d.items))
      .catch(() => {})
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

  async function addOverride() {
    if (!ovDay) return
    const row = await api<DateOverride>('/api/admin/date-overrides', {
      method: 'POST',
      body: JSON.stringify({ day: ovDay, closed_all_day: true, note: ovNote }),
    })
    setOverrides((prev) => [...prev.filter((x) => x.day !== row.day), row].sort((a, b) => a.day.localeCompare(b.day)))
    setOvDay('')
    setOvNote('')
  }

  async function removeOverride(day: string) {
    await api(`/api/admin/date-overrides/${day}`, { method: 'DELETE' })
    setOverrides((prev) => prev.filter((x) => x.day !== day))
  }

  const tabs: { id: Tab; label: string }[] = [
    { id: 'access', label: '开门' },
    { id: 'availability', label: '可约时段' },
    { id: 'overrides', label: '停约日' },
    { id: 'limits', label: '预约规则' },
    { id: 'classroom', label: '教室功能' },
    { id: 'notify', label: '通知' },
    { id: 'brand', label: '品牌发票' },
  ]

  function phonesText() {
    try {
      const arr = JSON.parse(s?.service_phones || '[]') as { label?: string; phone?: string }[]
      return arr.map((p) => `${p.label || '客服'}|${p.phone || ''}`).join('\n')
    } catch {
      return ''
    }
  }

  function setPhonesText(raw: string) {
    if (!s) return
    const phones = raw
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const [label, phone] = line.includes('|') ? line.split('|', 2) : ['客服', line]
        return { label: (label || '客服').trim(), phone: (phone || '').trim() }
      })
      .filter((p) => p.phone)
    setS({ ...s, service_phones: JSON.stringify(phones) })
  }

  function guideText() {
    try {
      const arr = JSON.parse(s?.guide_body || '[]') as {
        title?: string
        body?: string
        image_url?: string
        latitude?: number
        longitude?: number
        location_name?: string
      }[]
      return arr
        .map((g) => {
          const lines = [`${g.title || ''}`, `${g.body || ''}`]
          if (g.image_url) lines.push(`IMG:${g.image_url}`)
          if (g.latitude || g.longitude) {
            lines.push(`LAT:${g.latitude || 0}`)
            lines.push(`LNG:${g.longitude || 0}`)
          }
          if (g.location_name) lines.push(`NAME:${g.location_name}`)
          return lines.join('\n')
        })
        .join('\n---\n')
    } catch {
      return ''
    }
  }

  function setGuideText(raw: string) {
    if (!s) return
    const sections = raw
      .split(/\n---\n/)
      .map((block) => {
        const lines = block.trim().split('\n')
        const title = (lines[0] || '').trim()
        let image_url = ''
        let latitude = 0
        let longitude = 0
        let location_name = ''
        const bodyLines: string[] = []
        for (const line of lines.slice(1)) {
          if (line.startsWith('IMG:')) image_url = line.slice(4).trim()
          else if (line.startsWith('LAT:')) latitude = Number(line.slice(4).trim()) || 0
          else if (line.startsWith('LNG:')) longitude = Number(line.slice(4).trim()) || 0
          else if (line.startsWith('NAME:')) location_name = line.slice(5).trim()
          else bodyLines.push(line)
        }
        return {
          title,
          body: bodyLines.join('\n').trim(),
          image_url,
          latitude,
          longitude,
          location_name: location_name || title,
        }
      })
      .filter((g) => g.title)
    setS({ ...s, guide_body: JSON.stringify(sections) })
  }

  async function uploadQr(file: File) {
    if (!s) return
    const fd = new FormData()
    fd.append('file', file)
    const token = localStorage.getItem('lobn_staff_token') || ''
    const res = await fetch('/api/admin/uploads', {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: fd,
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data?.detail || '上传失败')
    setS({ ...s, service_qr_url: data.url })
  }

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
            <NumField
              label="默认排班容量"
              value={s.default_shift_capacity ?? 12}
              onChange={(v) => setS({ ...s, default_shift_capacity: v })}
            />
            <NumField
              label="未确认占座（秒）"
              value={s.pending_confirm_ttl_sec ?? 900}
              onChange={(v) => setS({ ...s, pending_confirm_ttl_sec: v })}
            />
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
            hint="开启后新单进入 pending_confirm；超时自动取消释放席位"
            checked={s.booking_requires_confirm}
            onChange={(v) => setS({ ...s, booking_requires_confirm: v })}
          />
        </Section>
      ) : null}

      {tab === 'overrides' ? (
        <Section title="停约日" description="单日全天不可约，或后续可改为自定义时段覆盖。">
          <div className="flex flex-wrap gap-2">
            <Input type="date" value={ovDay} onChange={(e) => setOvDay(e.target.value)} />
            <Input placeholder="备注" value={ovNote} onChange={(e) => setOvNote(e.target.value)} />
            <Button type="button" onClick={() => void addOverride()}>
              添加停约日
            </Button>
          </div>
          <ul className="mt-3 space-y-2 text-sm">
            {overrides.length === 0 ? (
              <li className="text-[var(--muted)]">暂无停约日</li>
            ) : (
              overrides.map((o) => (
                <li key={o.day} className="flex items-center justify-between rounded-lg border border-[var(--border)] px-3 py-2">
                  <span>
                    {o.day}
                    {o.closed_all_day ? ' · 全天停约' : ''}
                    {o.note ? ` · ${o.note}` : ''}
                  </span>
                  <Button variant="outline" onClick={() => void removeOverride(o.day)}>
                    删除
                  </Button>
                </li>
              ))
            )}
          </ul>
        </Section>
      ) : null}

      {tab === 'classroom' ? (
        <Section title="教室功能" description="开关关则小程序整块不出现。Wi‑Fi 密码会随公开接口下发，仅用于教室现场网。">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel>门店地址</FieldLabel>
              <Input
                value={s.address || ''}
                onChange={(e) => setS({ ...s, address: e.target.value })}
                placeholder="完整地址"
              />
            </div>
            <div>
              <FieldLabel>顶栏短地址</FieldLabel>
              <Input
                value={s.address_short || ''}
                onChange={(e) => setS({ ...s, address_short: e.target.value })}
                placeholder="空则自动截断"
              />
            </div>
            <div>
              <FieldLabel>纬度（gcj02）</FieldLabel>
              <Input
                type="number"
                step="any"
                value={String(s.latitude ?? 0)}
                onChange={(e) => setS({ ...s, latitude: Number(e.target.value) || 0 })}
              />
            </div>
            <div>
              <FieldLabel>经度（gcj02）</FieldLabel>
              <Input
                type="number"
                step="any"
                value={String(s.longitude ?? 0)}
                onChange={(e) => setS({ ...s, longitude: Number(e.target.value) || 0 })}
              />
            </div>
          </div>
          <div>
            <FieldLabel>客服二维码</FieldLabel>
            <div className="flex flex-wrap items-center gap-3">
              <Input
                value={s.service_qr_url || ''}
                onChange={(e) => setS({ ...s, service_qr_url: e.target.value })}
                placeholder="/uploads/..."
              />
              <input
                type="file"
                accept="image/*"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) void uploadQr(f).catch((err) => setError(err instanceof Error ? err.message : '上传失败'))
                }}
              />
              {s.service_qr_url ? (
                <img src={s.service_qr_url} alt="客服码" className="h-20 w-20 rounded border object-contain" />
              ) : null}
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel>Wi‑Fi 名称</FieldLabel>
              <Input value={s.wifi_ssid || ''} onChange={(e) => setS({ ...s, wifi_ssid: e.target.value })} />
            </div>
            <div>
              <FieldLabel>Wi‑Fi 密码</FieldLabel>
              <Input value={s.wifi_password || ''} onChange={(e) => setS({ ...s, wifi_password: e.target.value })} />
            </div>
          </div>
          <ToggleRow
            label="允许一键连接 Wi‑Fi"
            hint="关闭则只显示名称与密码"
            checked={!!s.wifi_connect_enabled}
            onChange={(v) => setS({ ...s, wifi_connect_enabled: v })}
          />
          <div>
            <FieldLabel>客服电话（每行：标签|号码）</FieldLabel>
            <textarea
              className="min-h-24 w-full rounded-md border border-[var(--border)] bg-white px-3 py-2 text-sm"
              value={phonesText()}
              onChange={(e) => setPhonesText(e.target.value)}
              placeholder={'前台|13800000000\n值班|13900000000'}
            />
          </div>
          <NumField
            label="次卡当次有效小时（0=当天结束）"
            value={s.session_valid_hours ?? 0}
            onChange={(v) => setS({ ...s, session_valid_hours: v })}
          />
          <ToggleRow
            label="打印凭证"
            hint="需总控拉取打印队列"
            checked={!!s.printer_enabled}
            onChange={(v) => setS({ ...s, printer_enabled: v })}
          />
          <ToggleRow
            label="学习排行"
            hint="按到场分钟"
            checked={s.rank_enabled !== false}
            onChange={(v) => setS({ ...s, rank_enabled: v })}
          />
          <ToggleRow
            label="积分"
            hint="只展示不抵扣"
            checked={s.points_enabled !== false}
            onChange={(v) => setS({ ...s, points_enabled: v })}
          />
          <NumField
            label="每小时积分"
            value={s.points_per_hour ?? 1}
            onChange={(v) => setS({ ...s, points_per_hour: v })}
          />
          <div>
            <FieldLabel>
              指引（用 --- 分隔；首行标题，次行起正文；可选 IMG: / LAT: / LNG: / NAME:，有坐标时小程序用地图打开）
            </FieldLabel>
            <textarea
              className="min-h-40 w-full rounded-md border border-[var(--border)] bg-white px-3 py-2 text-sm"
              value={guideText()}
              onChange={(e) => setGuideText(e.target.value)}
            />
          </div>
        </Section>
      ) : null}

      {tab === 'notify' ? (
        <Section title="通知" description="云端维护任务发送开课提醒；预约变动异步 POST 企微 webhook。">
          <NumField
            label="开课前提醒（分钟）"
            value={s.notify_before_minutes}
            onChange={(v) => setS({ ...s, notify_before_minutes: v })}
          />
          <ToggleRow
            label="预约变动企业微信通知"
            hint="创建 / 确认 / 取消时异步推送"
            checked={s.wecom_notify_bookings}
            onChange={(v) => setS({ ...s, wecom_notify_bookings: v })}
          />
          <div>
            <FieldLabel>企微机器人 Webhook</FieldLabel>
            <Input
              value={s.wecom_webhook || ''}
              onChange={(e) => setS({ ...s, wecom_webhook: e.target.value })}
              placeholder="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=..."
            />
          </div>
        </Section>
      ) : null}

      {tab === 'brand' ? (
        <Section title="品牌与发票" description="小程序展示文案；开票由学员申请、店员标记，不接税局。">
          <div>
            <FieldLabel>显示名称</FieldLabel>
            <Input value={s.display_name} onChange={(e) => setS({ ...s, display_name: e.target.value })} />
          </div>
          <div>
            <FieldLabel>欢迎语</FieldLabel>
            <Input value={s.welcome_message} onChange={(e) => setS({ ...s, welcome_message: e.target.value })} />
          </div>
          <div>
            <FieldLabel>紧急电话</FieldLabel>
            <Input
              value={s.emergency_phone || ''}
              onChange={(e) => setS({ ...s, emergency_phone: e.target.value })}
              placeholder="门店电话"
            />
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
