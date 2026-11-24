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
import { api } from '@/lib/api'
import { fmtDay, fmtTime } from '@/lib/utils'
import { Button, Card, Toggle } from '@/components/ui'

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

const INNER_OPTS = ['unknown', 'open', 'closed', 'fault'] as const

const doorLabel: Record<string, string> = {
  disconnected: '未连接',
  unknown: '未知',
  open: '开启',
  closed: '关闭',
  fault: '故障',
}

export function OverviewPage() {
  const [stats, setStats] = useState<Stats | null>(null)
  const [room, setRoom] = useState<Room | null>(null)
  const [error, setError] = useState('')

  const loadRoom = useCallback(async () => {
    const d = await api<{ items: Room[] }>('/api/admin/rooms')
    setRoom(d.items[0] || null)
  }, [])

  useEffect(() => {
    api<Stats>('/api/admin/stats')
      .then(setStats)
      .catch((e) => setError(e.message))
    loadRoom().catch(() => {})
  }, [loadRoom])

  async function patch(body: Record<string, unknown>) {
    if (!room) return
    const updated = await api<Room>(`/api/admin/rooms/${room.id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    })
    setRoom(updated)
  }

  if (error) return <p className="text-red-600">{error}</p>
  if (!stats) return <p className="text-slate-500">加载中…</p>

  const bookingData = stats.bookings_7d.map((d) => ({ day: fmtDay(d.ts), count: d.count }))
  const minutesData = stats.staff_grant_minutes_7d.map((d, i) => ({
    day: fmtDay(d.ts),
    grant: d.minutes,
    deduct: stats.deduct_minutes_7d[i]?.minutes || 0,
  }))
  const redeemData = stats.redeems_7d.map((d) => ({ day: fmtDay(d.ts), count: d.count }))

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">概览</h1>
        <p className="text-sm text-slate-500">
          {room?.name || '消防教室'} · 大门仅展示；里门由总控放行
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Card>
          <div className="text-sm text-slate-500">学员数</div>
          <div className="text-3xl font-semibold">{stats.users}</div>
        </Card>
        <Card>
          <div className="text-sm text-slate-500">进行中预约</div>
          <div className="text-3xl font-semibold">{stats.active_bookings}</div>
        </Card>
      </div>

      {room ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="font-medium">大门</h2>
              <span className="rounded bg-slate-100 px-2 py-0.5 text-xs">
                {doorLabel[room.gate.status] || room.gate.status}
              </span>
            </div>
            <p className="mb-2 text-sm text-slate-500">{room.gate.note}</p>
            <div className="mb-3 text-xs text-slate-400">
              {room.gate.connected ? '已接线' : '未接线（前期）'}
              {room.gate.updated_at ? ` · ${fmtTime(room.gate.updated_at)}` : ''}
            </div>
            <label className="mb-2 flex items-center gap-2 text-sm">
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

          <Card>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="font-medium">里门</h2>
              <span className="rounded bg-teal-50 px-2 py-0.5 text-xs text-teal-800">
                {doorLabel[room.inner.status] || room.inner.status}
              </span>
            </div>
            <p className="mb-2 text-sm text-slate-500">{room.inner.note}</p>
            <div className="mb-3 text-xs text-slate-400">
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
              教室启用
            </label>
          </Card>
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-medium">近 7 日预约次数</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bookingData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="day" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" name="预约" fill="#0f766e" radius={4} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <h2 className="mb-3 font-medium">发放 / 消耗分钟</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={minutesData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="day" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="grant" name="发放" stroke="#0f766e" strokeWidth={2} />
                <Line type="monotone" dataKey="deduct" name="消耗" stroke="#b91c1c" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card className="lg:col-span-2">
          <h2 className="mb-3 font-medium">近 7 日核销次数</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={redeemData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="day" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" name="核销" fill="#0369a1" radius={4} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </div>
  )
}
