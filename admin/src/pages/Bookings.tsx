import { Pager, SortTh, TableCard, Toolbar } from '@/components/DataTable'
import { Button, PageHeader } from '@/components/ui'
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

export function BookingsPage() {
  const list = usePagedList<Booking>('/api/admin/bookings', { key: 'start_ts', order: 'desc' })

  async function cancel(id: number) {
    if (!confirm(`取消预约 #${id}？将解冻时长并作废 pending 授权。`)) return
    await api(`/api/admin/bookings/${id}/cancel`, { method: 'POST' })
    await list.reload()
  }

  async function confirmBooking(id: number) {
    await api(`/api/admin/bookings/${id}/confirm`, { method: 'POST' })
    await list.reload()
  }

  if (list.error) return <p className="text-red-600">{list.error}</p>

  return (
    <div className="space-y-4">
      <PageHeader title="预约" description="管理场次、确认待审预约、取消并解冻时长。" />
      <Toolbar q={list.q} onQ={(v) => { list.setQ(v); list.setPage(1) }} placeholder="订单号 / 学员 ID">
        <select
          className="rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={list.filters.status || ''}
          onChange={(e) => list.setFilter('status', e.target.value)}
        >
          <option value="">全部状态</option>
          <option value="pending_confirm">待确认</option>
          <option value="booked">已预约</option>
          <option value="pending_pay">待支付</option>
          <option value="active">进行中</option>
          <option value="done">完成</option>
          <option value="cancelled">已取消</option>
        </select>
        <Button variant="outline" onClick={() => void list.reload()}>
          刷新
        </Button>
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
        {list.loading && !list.items.length ? (
          <tr>
            <td className="px-2 py-4 text-slate-400" colSpan={8}>
              加载中…
            </td>
          </tr>
        ) : null}
        {!list.loading && !list.items.length ? (
          <tr>
            <td className="px-2 py-4 text-slate-400" colSpan={8}>
              无数据
            </td>
          </tr>
        ) : null}
        {list.items.map((b) => (
          <tr key={b.id} className="border-b border-slate-100">
            <td className="px-2 py-2">{b.id}</td>
            <td className="px-2 py-2">{b.user_id}</td>
            <td className="px-2 py-2">{fmtTime(b.start_ts)}</td>
            <td className="px-2 py-2">{fmtTime(b.end_ts)}</td>
            <td className="px-2 py-2">{b.minutes}</td>
            <td className="px-2 py-2">{b.status}</td>
            <td className="px-2 py-2 font-mono text-xs">{b.order_id}</td>
            <td className="px-2 py-2">
              <div className="flex flex-wrap gap-1">
                {b.status === 'pending_confirm' ? (
                  <Button onClick={() => void confirmBooking(b.id)}>确认</Button>
                ) : null}
                {b.status === 'booked' || b.status === 'pending_pay' || b.status === 'pending_confirm' ? (
                  <Button variant="danger" onClick={() => void cancel(b.id)}>
                    取消
                  </Button>
                ) : (
                  !['pending_confirm'].includes(b.status) ? '—' : null
                )}
              </div>
            </td>
          </tr>
        ))}
      </TableCard>
    </div>
  )
}
