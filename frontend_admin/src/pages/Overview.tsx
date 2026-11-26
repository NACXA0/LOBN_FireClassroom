import { useCallback, useEffect, useState, type ReactNode } from 'react'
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
import {
  CalendarDays,
  DoorOpen,
  FileText,
  Link2,
  MapPin,
  RefreshCw,
  Settings2,
  Shield,
  Store,
  UserCog,
  Users,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '@/lib/api'
import { cachedGet, invalidatePrefix } from '@/lib/query'
import { fetchStaffMe, isPlatformConsole, type StaffMe } from '@/lib/staff'
import { useStore } from '@/lib/storeContext'
import { fmtDay, fmtTime, throttle } from '@/lib/utils'
import { ConfirmDialog } from '@/components/ConfirmDialog'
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
  gate?: Door | null
  inner?: Door | null
}

type StoreRow = {
  id: number
  name: string
  room_id?: number
  has_gate?: boolean
  has_inner?: boolean
  enabled?: boolean
}

type Business = {
  today_bookings: number
  pending_confirm: number
  week_deduct_minutes: number
  utilization_label?: string
}

type Occupancy = {
  state: string
  label: string
  center_online: boolean
}

type PlatformDash = {
  generated_at: number
  summary: {
    stores: number
    stores_enabled: number
    online: number
    managers: number
    missing_manager: number
    today_bookings: number
    pending_confirm: number
    active_bookings: number
    invoice_pending: number
    sessions_active: number
    users: number
  }
  stores: {
    id: number
    name: string
    enabled: boolean
    online: boolean
    has_manager: boolean
    hot_persons: number
    heartbeat_at: number
    has_gate: boolean
    has_inner: boolean
  }[]
  access: {
    admin_console_enabled: boolean
    within: Record<string, boolean>
  }
  alerts: { level: string; code: string; text: string }[]
}

const doorLabel: Record<string, string> = {
  disconnected: '未连接',
  unknown: '未知',
  open: '开启',
  closed: '关闭',
  fault: '故障',
}

const STATUS_OPTS = ['unknown', 'open', 'closed', 'fault'] as const

function DoorRow({
  title,
  door,
  expanded,
  onExpand,
  children,
}: {
  title: string
  door: Door
  expanded: boolean
  onExpand: () => void
  children: ReactNode
}) {
  const tone =
    door.status === 'open'
      ? 'text-emerald-700 bg-emerald-50'
      : door.status === 'fault'
        ? 'text-red-700 bg-red-50'
        : door.status === 'closed'
          ? 'text-slate-700 bg-slate-100'
          : 'text-amber-800 bg-amber-50'
  return (
    <div className="rounded-xl border border-[var(--border)]">
      <button type="button" className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left" onClick={onExpand}>
        <span className="font-medium">{title}</span>
        <span className={`rounded-full px-2.5 py-0.5 text-xs ${tone}`}>
          {door.label || doorLabel[door.status] || door.status}
          {door.updated_at ? ` · ${fmtTime(door.updated_at)}` : ''}
        </span>
      </button>
      {expanded ? <div className="border-t border-[var(--border)] px-4 py-3">{children}</div> : null}
    </div>
  )
}

function Lamp({ tone }: { tone: 'ok' | 'warn' | 'bad' | 'off' }) {
  const cls =
    tone === 'ok'
      ? 'bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,0.55)]'
      : tone === 'warn'
        ? 'bg-amber-400 shadow-[0_0_10px_rgba(251,191,36,0.45)]'
        : tone === 'bad'
          ? 'bg-red-500 shadow-[0_0_10px_rgba(239,68,68,0.45)]'
          : 'bg-slate-300'
  return <span className={`inline-block h-2.5 w-2.5 rounded-full ${cls}`} />
}

function PictStat({
  label,
  value,
  hint,
  tone = 'ok',
  to,
  icon,
}: {
  label: string
  value: ReactNode
  hint?: string
  tone?: 'ok' | 'warn' | 'bad' | 'off'
  to?: string
  icon: ReactNode
}) {
  const body = (
    <Card className="relative overflow-hidden">
      <div className="pointer-events-none absolute -right-4 -top-4 opacity-20">{icon}</div>
      <div className="relative flex items-center gap-2 text-sm text-[var(--muted)]">
        <Lamp tone={tone} />
        {label}
      </div>
      <div className="relative mt-1 text-3xl font-semibold tracking-tight">{value}</div>
      {hint ? <div className="relative mt-1 text-xs text-[var(--muted)]">{hint}</div> : null}
    </Card>
  )
  return to ? (
    <Link to={to} className="block transition hover:brightness-[0.98]">
      {body}
    </Link>
  ) : (
    body
  )
}

type AdminsOnline = {
  configured: {
    phone: string
    online: boolean
    last_seen_at: number | null
    ip: string
    is_self: boolean
  }[]
  online_extra: { phone: string; actor: string; last_seen_at: number; ip: string; is_self: boolean }[]
  online_count: number
  concurrency_note: string
}

function AdminOverview({ staff }: { staff: StaffMe }) {
  const [dash, setDash] = useState<PlatformDash | null>(null)
  const [admins, setAdmins] = useState<AdminsOnline | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    setBusy(true)
    setError('')
    try {
      const [d, a] = await Promise.all([
        api<PlatformDash>('/api/admin/platform-dashboard'),
        api<AdminsOnline>('/api/admin/admins/online').catch(() => null),
      ])
      setDash(d)
      setAdmins(a)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => {
      void load()
    }, 12_000)
    return () => window.clearInterval(timer)
  }, [load])

  if (error && !dash) return <p className="text-red-600">{error}</p>
  if (!dash) return <p className="text-[var(--muted)] animate-fade">加载中控…</p>

  const s = dash.summary
  const onlineTone: 'ok' | 'warn' | 'bad' =
    s.stores === 0 ? 'warn' : s.online === s.stores ? 'ok' : s.online === 0 ? 'bad' : 'warn'

  return (
    <div className="space-y-5">
      <PageHeader
        title="业务中控"
        description="平台整体运行。门店开通与状态请到「门店」；单店预约与营业由店长端处理。"
        actions={
          <div className="flex gap-2">
            <Button variant="outline" disabled={busy} onClick={() => void load()}>
              <RefreshCw size={14} className={busy ? 'animate-spin' : ''} />
              刷新
            </Button>
            <Button variant="outline" asChild>
              <Link to="/staff">店长</Link>
            </Button>
            <Button asChild>
              <Link to="/stores">门店</Link>
            </Button>
          </div>
        }
      />

      <div className="grid gap-3 stagger sm:grid-cols-2 lg:grid-cols-4">
        <PictStat
          label="现场在线"
          value={`${s.online}/${s.stores}`}
          hint="总控心跳 · 120s"
          tone={onlineTone}
          icon={<Store size={72} />}
          to="/stores"
        />
        <PictStat
          label="店长覆盖"
          value={`${s.managers}`}
          hint={s.missing_manager ? `${s.missing_manager} 店待配` : '齐全'}
          tone={s.missing_manager ? 'warn' : 'ok'}
          icon={<UserCog size={72} />}
          to="/staff"
        />
        <PictStat
          label="今日预约"
          value={s.today_bookings}
          hint={`进行中 ${s.active_bookings} · 待确认 ${s.pending_confirm}`}
          tone={s.pending_confirm ? 'warn' : 'ok'}
          icon={<CalendarDays size={72} />}
        />
        <PictStat
          label="学员 / 会话"
          value={s.users}
          hint={`有效管理会话 ${s.sessions_active}`}
          tone="ok"
          icon={<Users size={72} />}
          to="/sessions"
        />
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <PictStat
          label="上架门店"
          value={`${s.stores_enabled}/${s.stores}`}
          tone={s.stores_enabled ? 'ok' : 'warn'}
          icon={<MapPin size={64} />}
          to="/stores"
        />
        <PictStat
          label="待开发票"
          value={s.invoice_pending}
          tone={s.invoice_pending ? 'warn' : 'ok'}
          icon={<FileText size={64} />}
        />
        <PictStat
          label="管理端"
          value={dash.access.admin_console_enabled ? '开启' : '关闭'}
          hint={staff.username}
          tone={dash.access.admin_console_enabled ? 'ok' : 'bad'}
          icon={<Shield size={64} />}
          to="/settings"
        />
      </div>

      {admins ? (
        <Card>
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-medium">在线管理员</h2>
              <p className="text-xs text-[var(--muted)]">
                来自 config admin_phones · 当前在线 {admins.online_count} · {admins.concurrency_note}
              </p>
            </div>
            <Button variant="outline" asChild>
              <Link to="/sessions">会话</Link>
            </Button>
          </div>
          <ul className="flex flex-wrap gap-2 text-sm">
            {admins.configured.map((a) => (
              <li
                key={a.phone}
                className={`inline-flex items-center gap-2 rounded-full px-3 py-1.5 ${
                  a.online ? 'bg-emerald-50 text-emerald-900' : 'bg-slate-100 text-slate-600'
                }`}
              >
                <Lamp tone={a.online ? 'ok' : 'off'} />
                {a.phone}
                {a.is_self ? <span className="text-[10px] text-[var(--primary)]">我</span> : null}
                <span className="text-[10px] opacity-70">{a.online ? '在线' : '离线'}</span>
              </li>
            ))}
            {admins.online_extra.map((a) => (
              <li
                key={a.actor}
                className="inline-flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-1.5 text-emerald-900"
              >
                <Lamp tone="ok" />
                {a.phone || a.actor}
                {a.is_self ? <span className="text-[10px] text-[var(--primary)]">我</span> : null}
              </li>
            ))}
            {!admins.configured.length && !admins.online_extra.length ? (
              <li className="text-[var(--muted)]">暂无配置的管理员手机号</li>
            ) : null}
          </ul>
        </Card>
      ) : null}

      {dash.alerts.length ? (
        <Card className="border-amber-200/80 bg-gradient-to-r from-amber-50/80 to-white">
          <h2 className="mb-2 text-sm font-medium text-amber-950">中控告警</h2>
          <ul className="flex flex-wrap gap-2">
            {dash.alerts.map((a) => (
              <li
                key={a.code}
                className={`rounded-full px-3 py-1 text-xs ${
                  a.level === 'warn' ? 'bg-amber-100 text-amber-950' : 'bg-slate-100 text-slate-700'
                }`}
              >
                {a.text}
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      <Card>
        <div className="mb-3 flex items-center justify-between gap-2">
          <div>
            <h2 className="font-medium">门店速览</h2>
            <p className="text-xs text-[var(--muted)]">详情与趋势在门店表 / 门店详情</p>
          </div>
          <Button variant="outline" asChild>
            <Link to="/stores">全部门店</Link>
          </Button>
        </div>
        <ul className="divide-y divide-slate-100">
          {dash.stores.map((store) => (
            <li key={store.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
              <Link className="min-w-0 font-medium text-[var(--primary)] hover:underline" to={`/stores/${store.id}`}>
                {store.name}
              </Link>
              <span className="flex shrink-0 items-center gap-3 text-xs text-[var(--muted)]">
                <span className="inline-flex items-center gap-1.5">
                  <Lamp
                    tone={
                      !store.enabled ? 'off' : store.online ? (store.has_manager ? 'ok' : 'warn') : 'bad'
                    }
                  />
                  {!store.enabled ? '下架' : store.online ? '在线' : '离线'}
                </span>
                <span>{store.has_manager ? '有店长' : '缺店长'}</span>
              </span>
            </li>
          ))}
          {!dash.stores.length ? <li className="py-4 text-[var(--muted)]">暂无门店</li> : null}
        </ul>
      </Card>

      <div className="flex flex-wrap gap-2 text-xs text-[var(--muted)]">
        <span>更新 {fmtTime(dash.generated_at)}</span>
        <span>· 缓存约 8s</span>
      </div>
    </div>
  )
}

function StoreOverview() {
  const { activeStoreId, stores } = useStore()
  const [stats, setStats] = useState<Stats | null>(null)
  const [rooms, setRooms] = useState<Room[]>([])
  const [biz, setBiz] = useState<Business | null>(null)
  const [occ, setOcc] = useState<Occupancy | null>(null)
  const [staff, setStaff] = useState<StaffMe | null>(null)
  const [expanded, setExpanded] = useState<'gate' | 'inner' | null>(null)
  const [error, setError] = useState('')
  const [doorMsg, setDoorMsg] = useState('')
  const [doorBusy, setDoorBusy] = useState<'gate' | 'inner' | null>(null)

  const loadLive = useCallback(async () => {
    const [r, b, o] = await Promise.all([
      cachedGet<{ items: Room[] }>('/api/admin/rooms', undefined, 5_000),
      cachedGet<Business>('/api/admin/business', undefined, 8_000),
      api<Occupancy>('/api/admin/occupancy'),
    ])
    setRooms(r.items || [])
    setBiz(b)
    setOcc(o)
  }, [])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const [s, me] = await Promise.all([cachedGet<Stats>('/api/admin/stats'), fetchStaffMe()])
        if (cancelled) return
        setStats(s)
        setStaff(me)
        await loadLive()
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : '加载失败')
      }
    })()
    const tick = throttle(() => {
      void loadLive().catch(() => {})
    }, 8_000)
    const timer = setInterval(() => tick(), 8_000)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [loadLive])

  const activeStore = stores.find((s) => s.id === activeStoreId) ?? stores[0] ?? null
  const room = rooms.find((r) => activeStore?.room_id != null && r.id === activeStore.room_id) ?? rooms[0] ?? null
  const hasGate = activeStore ? !!activeStore.has_gate : true
  const hasInner = activeStore ? !!activeStore.has_inner : true
  const isOps = staff?.staff_role === 'ops' || (!staff?.can_edit_price && !staff?.is_admin)

  async function patch(body: Record<string, unknown>) {
    if (!room) return
    const updated = await api<Room>(`/api/admin/rooms/${room.id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    })
    invalidatePrefix('/api/admin/rooms')
    setRooms((prev) => prev.map((item) => (item.id === updated.id ? { ...item, ...updated } : item)))
  }

  const [doorConfirm, setDoorConfirm] = useState<'gate' | 'inner' | null>(null)

  async function openDoor(target: 'gate' | 'inner') {
    setDoorBusy(target)
    setDoorMsg('')
    try {
      const out = await api<{ accepted: boolean; reason?: string; message?: string }>('/api/admin/doors/open', {
        method: 'POST',
        body: JSON.stringify({ target, store_id: activeStore?.id }),
      })
      setDoorMsg(out.accepted ? out.message || '已下发' : out.reason || '未接受')
      setDoorConfirm(null)
    } catch (e) {
      setDoorMsg(e instanceof Error ? e.message : '开门失败')
    } finally {
      setDoorBusy(null)
    }
  }

  if (error) return <p className="text-red-600">{error}</p>
  if (!stats) return <p className="text-[var(--muted)] animate-fade">加载中…</p>

  const bookingData = stats.bookings_7d.map((d) => ({ day: fmtDay(d.ts), count: d.count }))
  const minutesData = stats.staff_grant_minutes_7d.map((d, i) => ({
    day: fmtDay(d.ts),
    grant: d.minutes,
    deduct: stats.deduct_minutes_7d[i]?.minutes || 0,
  }))

  return (
    <div className="space-y-5">
      <PageHeader
        title={activeStore?.name || room?.name || '本店大屏'}
        description={isOps ? '快捷开门 · 现场状态 · 今日运营' : '本店现场与营业摘要'}
        actions={
          <Button
            variant="outline"
            onClick={() => {
              void loadLive().catch(() => {})
              invalidatePrefix('/api/admin/stats')
            }}
          >
            <RefreshCw size={14} />
            刷新
          </Button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {hasGate ? (
          <button
            type="button"
            disabled={doorBusy === 'gate' || !room?.gate?.connected}
            onClick={() => setDoorConfirm('gate')}
            className="flex items-center gap-3 rounded-2xl border border-[var(--border)] bg-gradient-to-br from-emerald-50 to-white p-4 text-left shadow-sm transition hover:border-emerald-300 disabled:opacity-50"
          >
            <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-600 text-white">
              <DoorOpen size={22} />
            </span>
            <span>
              <span className="block text-base font-medium">开大门</span>
              <span className="text-xs text-[var(--muted)]">
                {room?.gate?.connected ? doorLabel[room.gate.status] || room.gate.status : '未接线'}
              </span>
            </span>
          </button>
        ) : null}
        {hasInner ? (
          <button
            type="button"
            disabled={doorBusy === 'inner'}
            onClick={() => setDoorConfirm('inner')}
            className="flex items-center gap-3 rounded-2xl border border-[var(--border)] bg-gradient-to-br from-teal-50 to-white p-4 text-left shadow-sm transition hover:border-teal-300 disabled:opacity-50"
          >
            <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-teal-700 text-white">
              <DoorOpen size={22} />
            </span>
            <span>
              <span className="block text-base font-medium">开里门</span>
              <span className="text-xs text-[var(--muted)]">{doorLabel[room?.inner?.status || ''] || '教室门'}</span>
            </span>
          </button>
        ) : null}
        <Link
          to="/bookings"
          className="flex items-center gap-3 rounded-2xl border border-[var(--border)] bg-white p-4 shadow-sm transition hover:border-[var(--primary)]/40"
        >
          <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-[var(--primary-soft)] text-[var(--primary)]">
            <Users size={22} />
          </span>
          <span>
            <span className="block text-base font-medium">预约</span>
            <span className="text-xs text-[var(--muted)]">
              今日 {biz?.today_bookings ?? '—'} · 待确认 {biz?.pending_confirm ?? '—'}
            </span>
          </span>
        </Link>
        <Link
          to="/store"
          className="flex items-center gap-3 rounded-2xl border border-[var(--border)] bg-white p-4 shadow-sm transition hover:border-[var(--primary)]/40"
        >
          <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-amber-50 text-amber-800">
            <Settings2 size={22} />
          </span>
          <span>
            <span className="block text-base font-medium">本店资料</span>
            <span className="text-xs text-[var(--muted)]">Wi‑Fi / 客服 / 地址</span>
          </span>
        </Link>
      </div>
      {doorMsg ? <p className="text-sm text-[var(--muted)]">{doorMsg}</p> : null}

      <div className="grid gap-4 stagger sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="占用" value={occ?.label ?? '—'} hint={occ?.center_online ? '总控在线' : '总控离线或无心跳'} />
        <Stat label="进行中" value={stats.active_bookings} />
        <Stat label="今日预约" value={biz?.today_bookings ?? '—'} hint={biz?.utilization_label} />
        <Stat label="待确认" value={biz?.pending_confirm ?? '—'} hint={`近7日消耗 ${biz?.week_deduct_minutes ?? 0} 分钟`} />
      </div>

      {room ? (
        <Card>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">{room.name}</h2>
            <div className="flex flex-wrap items-center gap-4 text-sm">
              <span className={`inline-flex items-center gap-2 ${occ?.center_online ? 'text-emerald-700' : 'text-[var(--muted)]'}`}>
                {occ?.center_online ? <span className="live-dot" /> : <Link2 size={14} />}
                {occ?.center_online ? '总控在线' : '总控离线'}
              </span>
              <label className="flex items-center gap-2">
                <span className="text-[var(--muted)]">启用</span>
                <Toggle checked={room.enabled} onCheckedChange={(v) => void patch({ enabled: v })} />
              </label>
            </div>
          </div>
          <div className="space-y-2">
            {hasGate && room.gate ? (
              <DoorRow
                title="大门"
                door={room.gate}
                expanded={expanded === 'gate'}
                onExpand={() => setExpanded((cur) => (cur === 'gate' ? null : 'gate'))}
              >
                {room.gate.note ? <p className="mb-3 text-sm text-[var(--muted)]">{room.gate.note}</p> : null}
                <label className="mb-3 flex items-center gap-2 text-sm">
                  <Toggle
                    checked={room.gate.connected}
                    onCheckedChange={(v) =>
                      void patch({ gate_connected: v, gate_status: v ? 'unknown' : 'disconnected' })
                    }
                  />
                  已接线
                </label>
                <div className="flex flex-wrap gap-2">
                  {STATUS_OPTS.map((s) => (
                    <Button
                      key={s}
                      variant="outline"
                      disabled={!room.gate?.connected}
                      onClick={() => void patch({ gate_status: s })}
                    >
                      {doorLabel[s]}
                    </Button>
                  ))}
                </div>
              </DoorRow>
            ) : null}
            {hasInner && room.inner ? (
              <DoorRow
                title="里门"
                door={room.inner}
                expanded={expanded === 'inner'}
                onExpand={() => setExpanded((cur) => (cur === 'inner' ? null : 'inner'))}
              >
                {room.inner.note ? <p className="mb-3 text-sm text-[var(--muted)]">{room.inner.note}</p> : null}
                <div className="flex flex-wrap gap-2">
                  {STATUS_OPTS.map((s) => (
                    <Button key={s} variant="outline" onClick={() => void patch({ inner_status: s })}>
                      {doorLabel[s]}
                    </Button>
                  ))}
                </div>
              </DoorRow>
            ) : null}
          </div>
        </Card>
      ) : null}

      {!isOps ? (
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
        </div>
      ) : (
        <Card>
          <h2 className="mb-2 font-medium">运营速览</h2>
          <p className="text-sm text-[var(--muted)]">
            学员 {stats.users} · 进行中 {stats.active_bookings} · 近 7 日消耗 {biz?.week_deduct_minutes ?? 0} 分钟
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="outline" asChild>
              <Link to="/users">学员</Link>
            </Button>
            <Button variant="outline" asChild>
              <Link to="/activity">开门记录</Link>
            </Button>
          </div>
        </Card>
      )}

      <ConfirmDialog
        open={doorConfirm != null}
        onOpenChange={(v) => {
          if (!v) setDoorConfirm(null)
        }}
        title={doorConfirm === 'inner' ? '确认开里门' : '确认开大门'}
        description="将向现场总控下发开门指令。请输入「确认」继续。"
        confirmLabel="开门"
        busy={doorBusy != null}
        onConfirm={() => (doorConfirm ? openDoor(doorConfirm) : undefined)}
      />
    </div>
  )
}

export function OverviewPage() {
  const [staff, setStaff] = useState<StaffMe | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    fetchStaffMe()
      .then(setStaff)
      .catch((e) => setError(e instanceof Error ? e.message : '加载失败'))
  }, [])

  if (error) return <p className="text-red-600">{error}</p>
  if (!staff) return <p className="text-[var(--muted)] animate-fade">加载中…</p>

  if (isPlatformConsole(staff)) return <AdminOverview staff={staff} />
  return <StoreOverview />
}
