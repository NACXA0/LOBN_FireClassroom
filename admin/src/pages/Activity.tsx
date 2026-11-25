import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { fmtTime } from '@/lib/utils'
import { Card, PageHeader } from '@/components/ui'

type EventRow = {
  id: number
  ts: number
  actor: string
  action: string
  detail: string
  ref_type: string
  ref_id: string
}

type DoorReq = {
  id: number
  grant_id: string
  user_id: number
  status: string
  created_at: number
  consumed_at: number
}

const actionLabel: Record<string, string> = {
  settings_update: '更新设置',
  booking_cancel: '取消预约',
  booking_confirm: '确认预约',
}

export function ActivityPage() {
  const [events, setEvents] = useState<EventRow[]>([])
  const [doors, setDoors] = useState<DoorReq[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([
      api<{ items: EventRow[] }>('/api/admin/events?page_size=40'),
      api<{ items: DoorReq[] }>('/api/admin/door-requests?page_size=40'),
    ])
      .then(([e, d]) => {
        setEvents(e.items)
        setDoors(d.items)
      })
      .catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [])

  if (error) return <p className="text-red-600">{error}</p>

  return (
    <div className="space-y-5">
      <PageHeader
        title="通知与日志"
        description="管理操作审计 + 小程序开门请求流水。人脸抓拍统计在总控 / 监控侧，云端不存向量。"
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="animate-rise">
          <h2 className="mb-3 font-semibold">管理事件</h2>
          <ul className="max-h-[28rem] space-y-2 overflow-y-auto text-sm">
            {events.length === 0 ? (
              <li className="text-[var(--muted)]">暂无记录</li>
            ) : (
              events.map((e) => (
                <li
                  key={e.id}
                  className="rounded-lg border border-[var(--border)] bg-white/60 px-3 py-2 transition hover:border-[var(--primary)]/30"
                >
                  <div className="flex justify-between gap-2">
                    <span className="font-medium">{actionLabel[e.action] || e.action}</span>
                    <span className="text-xs text-[var(--muted)]">{fmtTime(e.ts)}</span>
                  </div>
                  <div className="mt-0.5 text-xs text-[var(--muted)]">
                    {e.actor}
                    {e.detail ? ` · ${e.detail}` : ''}
                    {e.ref_id ? ` · ${e.ref_type}:{e.ref_id}` : ''}
                  </div>
                </li>
              ))
            )}
          </ul>
        </Card>

        <Card className="animate-rise" style={{ animationDelay: '0.08s' }}>
          <h2 className="mb-3 font-semibold">开门请求</h2>
          <ul className="max-h-[28rem] space-y-2 overflow-y-auto text-sm">
            {doors.length === 0 ? (
              <li className="text-[var(--muted)]">暂无请求</li>
            ) : (
              doors.map((d) => (
                <li
                  key={d.id}
                  className="rounded-lg border border-[var(--border)] bg-white/60 px-3 py-2 transition hover:border-[var(--primary)]/30"
                >
                  <div className="flex justify-between gap-2">
                    <span className="font-mono text-xs">{d.grant_id}</span>
                    <span className="rounded-full bg-[var(--primary-soft)] px-2 py-0.5 text-xs text-[var(--primary)]">
                      {d.status}
                    </span>
                  </div>
                  <div className="mt-0.5 text-xs text-[var(--muted)]">
                    学员 {d.user_id} · {fmtTime(d.created_at)}
                    {d.consumed_at ? ` → ${fmtTime(d.consumed_at)}` : ''}
                  </div>
                </li>
              ))
            )}
          </ul>
        </Card>
      </div>
    </div>
  )
}
