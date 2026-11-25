import { useCallback, useEffect, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Link } from 'react-router-dom'
import { api } from '@/lib/api'
import { fmtDay, fmtTime } from '@/lib/utils'
import { Button, Card, PageHeader, Stat, Toggle } from '@/components/ui'

type Stats = {
  users: number
  active_bookings: number
  bookings_7d: { ts: number; count: number }[]
  staff_grant_minutes_7d: { ts: number; minutes: number }[]
  deduct_minutes_7d: { ts: number; minutes: number }[]
  redeems_7d: { ts: number; count: number }[]
}

type Door = {
  connected: boolean
  status: string
  updated_at: number
  label: string
  note: string
}

type Room = {
  id: number
  name: string
  enabled: boolean
  gate: Door
  inner: Door
}

type Business = {
  today_bookings: number
  pending_confirm: number
  week_deduct_minutes: number
  utilization_label?: string
  today_booked_minutes?: number
}

type Occupancy = {
  state: string
  label: string
  inner_status: string
  center_online: boolean
  center_heartbeat_at: number
}

const INNER_OPTS = ['unknown', 'open', 'closed', 'fault'] as const

const doorLabel: Record<string, string> = {
  disconnected: '未连接',
  unknown: '未知',
  open: '开启',
  closed: '关闭',
  fault: '故障',
}

function occupancyTone(status: string) {
  if (status === 'open') return 'text-emerald-700 bg-emerald-50'
  if (status === 'fault') return 'text-red-700 bg-red-50'
  if (status === 'closed') return 'text-slate-700 bg-slate-100'
  return 'text-amber-800 bg-amber-50'
}

export function OverviewPage() {
  const [stats, setStats] = useState<Stats | null>(null)
  const [room, setRoom] = useState<Room | null>(null)
  const [biz, setBiz] = useState<Business | null>(null)
  const [occ, setOcc] = useState<Occupancy | null>(null)
  const [error, setError] = useState('')

  const loadRoom = useCallback(async () => {
    const d = await api<{ items: Room[] }>('/api/admin/rooms')
    setRoom(d.items[0] || null)
  }, [])

  const loadLive = useCallback(async () => {
    const [b, o] = await Promise.all([
      api<Business>('/api/admin/business'),
      api<Occupancy>('/api/admin/occupancy'),
    ])
    setBiz(b)
    setOcc(o)
    await loadRoom()
  }, [loadRoom])

  useEffect(() => {
    api<Stats>('/api/admin/stats')
      .then(setStats)
      .catch((e) => setError(e.message))
    loadLive().catch(() => {})
    const t = setInterval(() => {
      void loadLive().catch(() => {})
    }, 10000)
    return () => clearInterval(t)
  }, [loadLive])

  async function patch(body: Record<string, unknown>) {
    if (!room) return
    const updated = await api<Room>(`/api/admin/rooms/${room.id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    })
    setRoom(updated)
  }

  if (error) return <p className="text-red-600">{error}</p>
  if (!stats) return <p className="text-[var(--muted)] animate-fade">加载中…</p>

  const bookingData = stats.bookings_7d.map((d) => ({ day: fmtDay(d.ts), count: d.count }))
  const minutesData = stats.staff_grant_minutes_7d.map((d, i) => ({
    day: fmtDay(d.ts),
    grant: d.minutes,
    deduct: stats.deduct_minutes_7d[i]?.minutes || 0,
  }))
  const redeemData = stats.redeems_7d.map((d) => ({ day: fmtDay(d.ts), count: d.count }))

  return (
    <div className="space-y-5">
      <PageHeader
        title={room?.name || '消防教室'}
        description="实时门态类似车位看板：大门仅展示，里门由总控放行。预约与开门策略见系统设置。"
        actions={
          <div className="flex gap-2">
            <Button variant="outline" asChild>
              <Link to="/orders">营业</Link>
            </Button>
            <Button asChild>
              <Link to="/settings">设置</Link>
            </Button>
          </div>
        }
      />

      <div className="grid gap-4 stagger sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="占用"
          value={occ?.label ?? '—'}
          hint={occ?.center_online ? '总控在线' : '总控离线或无心跳'}
        />
        <Stat label="进行中预约" value={stats.active_bookings} />
        <Stat label="今日预约" value={biz?.today_bookings ?? '—'} hint={biz?.utilization_label} />
        <Stat label="待确认" value={biz?.pending_confirm ?? '—'} hint={`近7日消耗 ${biz?.week_deduct_minutes ?? 0} 分钟`} />
      </div>

      {room ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Card className="animate-rise">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <div className="text-xs uppercase tracking-wider text-[var(--muted)]">大门</div>
                <h2 className="text-lg font-semibold">{room.gate.label || '大门'}</h2>
              </div>
              <span className={`inline-flex items-center gap-2 rounded-full px-2.5 py-1 text-xs ${occupancyTone(room.gate.status)}`}>
                {room.gate.connected ? <span className="live-dot" /> : null}
                {doorLabel[room.gate.status] || room.gate.status}
              </span>
            </div>
            <p className="mb-3 text-sm text-[var(--muted)]">{room.gate.note}</p>
            <div className="mb-3 text-xs text-[var(--muted)]">
              {room.gate.connected ? '已接线' : '未接线（前期）'}
              {room.gate.updated_at ? ` · ${fmtTime(room.gate.updated_at)}` : ''}
            </div>
            <label className="mb-3 flex items-center gap-2 text-sm">
              <Toggle
                checked={room.gate.connected}
                onCheckedChange={(v) =>
                  void patch({ gate_connected: v, gate_status: v ? 'unknown' : 'disconnected' })
                }
              />
              标记大门已接线
            </label>
            {room.gate.connected ? (
              <div className="flex flex-wrap gap-2">
                {(['unknown', 'open', 'closed', 'fault'] as const).map((s) => (
                  <Button key={s} variant="outline" onClick={() => void patch({ gate_status: s })}>
                    {doorLabel[s]}
                  </Button>
                ))}
              </div>
            ) : null}
          </Card>

          <Card className="animate-rise" style={{ animationDelay: '0.06s' }}>
            <div className="mb-3 flex items-center justify-between">
              <div>
                <div className="text-xs uppercase tracking-wider text-[var(--muted)]">里门 · 教室</div>
                <h2 className="text-lg font-semibold">{room.inner.label || '里门'}</h2>
              </div>
              <span className={`rounded-full px-2.5 py-1 text-xs ${occupancyTone(room.inner.status)}`}>
                {doorLabel[room.inner.status] || room.inner.status}
              </span>
            </div>
            <p className="mb-3 text-sm text-[var(--muted)]">{room.inner.note}</p>
            <div className="mb-3 text-xs text-[var(--muted)]">
              {room.inner.updated_at ? fmtTime(room.inner.updated_at) : '尚无上报'}
            </div>
            <div className="mb-3 flex flex-wrap gap-2">
              {INNER_OPTS.map((s) => (
                <Button key={s} variant="outline" onClick={() => void patch({ inner_status: s })}>
                  {doorLabel[s]}
                </Button>
              ))}
            </div>
            <label className="flex items-center gap-2 text-sm">
              <Toggle checked={room.enabled} onCheckedChange={(v) => void patch({ enabled: v })} />
              教室启用预约
            </label>
          </Card>
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-medium">近 7 日预约</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bookingData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#d5ded8" />
                <XAxis dataKey="day" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" name="预约" fill="#1a6b5c" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <h2 className="mb-3 font-medium">发放 / 消耗分钟</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={minutesData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#d5ded8" />
                <XAxis dataKey="day" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="grant" name="发放" stroke="#1a6b5c" strokeWidth={2.5} dot={false} />
                <Line type="monotone" dataKey="deduct" name="消耗" stroke="#c45c26" strokeWidth={2.5} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card className="lg:col-span-2">
          <h2 className="mb-3 font-medium">近 7 日核销</h2>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={redeemData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#d5ded8" />
                <XAxis dataKey="day" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" name="核销" fill="#0f5f8a" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </div>
  )
}
