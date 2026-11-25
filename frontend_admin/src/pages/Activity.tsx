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
  result?: string
  passage_people?: number
  passage_strangers?: number
  created_at: number
  consumed_at: number
}

const actionLabel: Record<string, string> = {
  settings_update: '更新设置',
  booking_cancel: '取消预约',
  booking_confirm: '确认预约',
  wecom_fail: '企微失败',
  wecom_skip: '企微跳过',
  invoice_issued: '发票已开',
  invoice_rejected: '发票驳回',
  date_override: '停约日',
  date_override_delete: '删除停约日',
}

const resultLabel: Record<string, string> = {
  opened: '已开',
  denied: '拒绝',
  unknown: '未知',
  '': '—',
}

export function ActivityPage() {
  const [events, setEvents] = useState<EventRow[]>([])
  const [doors, setDoors] = useState<DoorReq[]>([])
  const [error, setError] = useState('')
  const [actionFilter, setActionFilter] = useState('')

  useEffect(() => {
    const q = actionFilter ? `?page_size=40&action=${encodeURIComponent(actionFilter)}` : '?page_size=40'
    Promise.all([
      api<{ items: EventRow[] }>(`/api/admin/events${q}`),
      api<{ items: DoorReq[] }>('/api/admin/door-requests?page_size=40'),
    ])
      .then(([e, d]) => {
        setEvents(e.items)
        setDoors(d.items)
      })
      .catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [actionFilter])

  if (error) return <p className="text-red-600">{error}</p>

  return (
    <div className="space-y-5">
      <PageHeader
        title="通知与日志"
        description="管理操作审计（保留 90 天）+ 开门请求结果。通行摘要仅人数，云端不存抓拍。"
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="animate-rise">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 className="font-semibold">管理事件</h2>
            <select
              className="rounded-lg border border-[var(--border)] bg-white px-2 py-1 text-xs"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
            >
              <option value="">全部动作</option>
              {Object.entries(actionLabel).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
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
                    {e.ref_id ? ` · ${e.ref_type}:${e.ref_id}` : ''}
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
                      {d.result ? ` · ${resultLabel[d.result] || d.result}` : ''}
                    </span>
                  </div>
                  <div className="mt-0.5 text-xs text-[var(--muted)]">
                    学员 {d.user_id} · {fmtTime(d.created_at)}
                    {d.consumed_at ? ` → ${fmtTime(d.consumed_at)}` : ''}
                    {d.passage_people || d.passage_strangers
                      ? ` · 通行 ${d.passage_people || 0} 人 / 陌生 ${d.passage_strangers || 0}`
                      : ''}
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
