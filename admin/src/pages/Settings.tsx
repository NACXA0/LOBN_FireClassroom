import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { Button, Card, FieldLabel, Input, Toggle } from '@/components/ui'

type Settings = {
  button_open_enabled: boolean
  face_auto_open: boolean
  require_face_to_open: boolean
  grant_window_lead_sec: number
  open_minute_start: number
  open_minute_end: number
  updated_at: number
}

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
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState('')

  async function load() {
    try {
      setS(await api<Settings>('/api/admin/settings'))
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  async function save() {
    if (!s) return
    setSaving(true)
    setMsg('')
    try {
      const updated = await api<Settings>('/api/admin/settings', {
        method: 'PATCH',
        body: JSON.stringify({
          button_open_enabled: s.button_open_enabled,
          face_auto_open: s.face_auto_open,
          require_face_to_open: s.require_face_to_open,
          grant_window_lead_sec: s.grant_window_lead_sec,
          open_minute_start: s.open_minute_start,
          open_minute_end: s.open_minute_end,
        }),
      })
      setS(updated)
      setMsg('已保存，总控约 30 秒内同步')
    } catch (e) {
      setMsg(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  if (error) return <p className="text-red-600">{error}</p>
  if (!s) return <p className="text-slate-500">加载中…</p>

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">系统设置</h1>
        <p className="text-sm text-slate-500">
          小程序开门与人脸策略。人脸是预约窗口内的可选便利；未录入也可按钮开门（除非开启强制人脸）。
        </p>
      </div>

      <Card className="space-y-4">
        <h2 className="font-medium">开门策略</h2>
        <label className="flex items-center justify-between gap-4 text-sm">
          <span>
            允许小程序按钮开门
            <span className="mt-0.5 block text-slate-500">有效预约窗口内点击即可请求开里门</span>
          </span>
          <Toggle
            checked={s.button_open_enabled}
            onCheckedChange={(v) => setS({ ...s, button_open_enabled: v })}
          />
        </label>
        <label className="flex items-center justify-between gap-4 text-sm">
          <span>
            人脸自动开门
            <span className="mt-0.5 block text-slate-500">相机识别到已录入人脸且有有效授权时自动开</span>
          </span>
          <Toggle checked={s.face_auto_open} onCheckedChange={(v) => setS({ ...s, face_auto_open: v })} />
        </label>
        <label className="flex items-center justify-between gap-4 text-sm">
          <span>
            必须录入人脸才能按钮开门
            <span className="mt-0.5 block text-slate-500">关闭时人脸仅为便利项</span>
          </span>
          <Toggle
            checked={s.require_face_to_open}
            onCheckedChange={(v) => setS({ ...s, require_face_to_open: v })}
          />
        </label>
      </Card>

      <Card className="space-y-4">
        <h2 className="font-medium">时段与窗口</h2>
        <div>
          <FieldLabel>提前开门（秒）</FieldLabel>
          <Input
            type="number"
            min={0}
            max={7200}
            value={s.grant_window_lead_sec}
            onChange={(e) => setS({ ...s, grant_window_lead_sec: Number(e.target.value) || 0 })}
          />
          <p className="mt-1 text-xs text-slate-500">预约开始前多少秒可开门，默认 600（10 分钟）</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <FieldLabel>开放开始</FieldLabel>
            <Input
              type="time"
              value={minutesToHm(s.open_minute_start)}
              onChange={(e) => setS({ ...s, open_minute_start: hmToMinutes(e.target.value) })}
            />
          </div>
          <div>
            <FieldLabel>开放结束</FieldLabel>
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
        <p className="text-xs text-slate-500">按 Asia/Shanghai。00:00–23:59 表示全天。支持跨午夜（如 22:00–06:00）。</p>
      </Card>

      <div className="flex items-center gap-3">
        <Button disabled={saving} onClick={() => void save()}>
          {saving ? '保存中…' : '保存'}
        </Button>
        {msg ? <span className="text-sm text-slate-600">{msg}</span> : null}
      </div>
    </div>
  )
}
