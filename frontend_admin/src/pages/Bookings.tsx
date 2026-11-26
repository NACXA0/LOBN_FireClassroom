import { useState } from 'react'
import { Pager, SortTh, TableCard, TableEmpty, Toolbar } from '@/components/DataTable'
import { Button, PageHeader, Segmented } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'
import { fmtTime } from '@/lib/utils'

type Booking = {
  id: number
  user_id: number
  room_id: number
  start_ts: number
  end_ts: number
  status: string
  order_id: string
  minutes: number
}

const statusText: Record<string, string> = {
  pending_pay: '待支付',
  pending_confirm: '待确认',
  booked: '已预约',
  active: '进行中',
  done: '完成',
  cancelled: '已取消',
}

export function BookingsPage() {
  const list = usePagedList<Booking>('/api/admin/bookings', { key: 'start_ts', order: 'desc' })
  const [busyId, setBusyId] = useState<number | null>(null)
  const [actionError, setActionError] = useState('')

  async function run(id: number, task: () => Promise<void>) {
    setBusyId(id)
    setActionError('')
    try {
      await task()
      await list.reload()
    } catch (e) {
      setActionError(e instanceof Error ? e.message : '操作失败')
    } finally {
      setBusyId(null)
    }
  }

  function cancel(id: number) {
    if (!confirm(`取消预约 #${id}？取消后释放这次预约占用的权益`)) return
    void run(id, () => api(`/api/admin/bookings/${id}/cancel`, { method: 'POST' }))
  }

  function confirmBooking(id: number) {
    void run(id, () => api(`/api/admin/bookings/${id}/confirm`, { method: 'POST' }))
  }

  return (
    <div className="space-y-4">
      <PageHeader title="预约" />
      {actionError ? <p className="text-sm text-red-600">{actionError}</p> : null}
      <Toolbar
        q={list.q}
        onQ={(v) => {
          list.setQ(v)
          list.setPage(1)
        }}
        placeholder="订单号 / 学员 ID"
        onRefresh={() => void list.reload()}
        refreshing={list.loading}
      >
        <Segmented
          value={list.filters.status || ''}
          onChange={(v) => list.setFilter('status', v)}
          options={[
            { value: '', label: '全部' },
            { value: 'pending_confirm', label: '待确认' },
            { value: 'booked', label: '已预约' },
            { value: 'active', label: '进行中' },
            { value: 'done', label: '完成' },
            { value: 'cancelled', label: '已取消' },
          ]}
        />
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="ID" col="id" sort={list.sort} onSort={list.onSort} />
            <SortTh label="学员" col="user_id" sort={list.sort} onSort={list.onSort} />
            <SortTh label="开始" col="start_ts" sort={list.sort} onSort={list.onSort} />
            <SortTh label="结束" col="end_ts" sort={list.sort} onSort={list.onSort} />
            <SortTh label="分钟" col="minutes" sort={list.sort} onSort={list.onSort} />
            <SortTh label="状态" col="status" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">订单</th>
            <th className="px-2 py-2">操作</th>
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((b) => {
          const busy = busyId !== null
          return (
            <tr key={b.id} className="border-b border-slate-100">
              <td className="px-2 py-2">{b.id}</td>
              <td className="px-2 py-2">{b.user_id}</td>
              <td className="px-2 py-2">{fmtTime(b.start_ts)}</td>
              <td className="px-2 py-2">{fmtTime(b.end_ts)}</td>
              <td className="px-2 py-2">{b.minutes}</td>
              <td className="px-2 py-2">{statusText[b.status] || b.status}</td>
              <td className="px-2 py-2 font-mono text-xs">{b.order_id}</td>
              <td className="px-2 py-2">
                <div className="flex flex-wrap gap-1">
                  {b.status === 'pending_confirm' ? (
                    <Button disabled={busy} onClick={() => confirmBooking(b.id)}>
                      确认
                    </Button>
                  ) : null}
                  {b.status === 'booked' || b.status === 'pending_pay' || b.status === 'pending_confirm' ? (
                    <Button variant="danger" disabled={busy} onClick={() => cancel(b.id)}>
                      取消
                    </Button>
                  ) : b.status !== 'pending_confirm' ? (
                    '—'
                  ) : null}
                </div>
              </td>
            </tr>
          )
        })}
        {!list.items.length ? (
          <TableEmpty colSpan={8} loading={list.loading} error={list.error} empty="暂无预约" />
        ) : null}
      </TableCard>
    </div>
  )
}
