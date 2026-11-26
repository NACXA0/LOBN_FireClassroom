import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Pager, SortTh, TableCard, Toolbar } from '@/components/DataTable'
import { PageHeader, Stat } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'
import { fmtTime } from '@/lib/utils'

type Order = {
  id: number
  order_id: string
  user_id: number
  room_id: number
  start_ts: number
  end_ts: number
  minutes: number
  status: string
  created_at: number
}

type Business = {
  today_bookings: number
  week_bookings: number
  week_deduct_minutes: number
  week_grant_minutes: number
  pending_confirm: number
  invoice_title: string
  invoice_tax_no: string
  display_name: string
  utilization_label?: string
  today_booked_minutes?: number
  today_open_minutes?: number
}

const statusText: Record<string, string> = {
  pending_pay: '待支付',
  pending_confirm: '待确认',
  booked: '已预约',
  active: '进行中',
  done: '完成',
  cancelled: '已取消',
}

/** 预约订单（booking）。商品订单见 /product-orders，发票见 /invoices。 */
export function OrdersPage() {
  const list = usePagedList<Order>('/api/admin/orders', { key: 'created_at', order: 'desc' })
  const [biz, setBiz] = useState<Business | null>(null)

  useEffect(() => {
    api<Business>('/api/admin/business')
      .then(setBiz)
      .catch(() => {})
  }, [])

  return (
    <div className="space-y-5">
      <PageHeader
        title="预约订单"
        description="教室预约记录。商品订单与发票已拆至营业菜单。"
      />

      <p className="text-sm text-[var(--muted)]">
        商品订单请前往 <Link className="text-[var(--primary)] underline" to="/product-orders">商品订单</Link>
        ，开票请前往 <Link className="text-[var(--primary)] underline" to="/invoices">发票</Link>。
      </p>

      <div className="grid gap-4 stagger sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="今日预约" value={biz?.today_bookings ?? '—'} hint={biz?.utilization_label} />
        <Stat label="本周预约" value={biz?.week_bookings ?? '—'} />
        <Stat label="本周消耗分钟" value={biz?.week_deduct_minutes ?? '—'} />
        <Stat label="待确认" value={biz?.pending_confirm ?? '—'} />
      </div>

      <Toolbar
        q={list.q}
        onQ={(v) => {
          list.setQ(v)
          list.setPage(1)
        }}
        placeholder="订单号 / 学员 ID"
      >
        <select
          className="rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={list.filters.status || ''}
          onChange={(e) => list.setFilter('status', e.target.value)}
        >
          <option value="">全部状态</option>
          {Object.entries(statusText).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </Toolbar>

      {list.error ? <p className="text-red-600">{list.error}</p> : null}

      <TableCard
        headers={
          <>
            <SortTh label="订单" col="order_id" sort={list.sort} onSort={list.onSort} />
            <th className="px-3 py-2 font-medium">学员</th>
            <th className="px-3 py-2 font-medium">时段</th>
            <th className="px-3 py-2 font-medium">分钟</th>
            <th className="px-3 py-2 font-medium">状态</th>
            <th className="px-3 py-2 font-medium">创建</th>
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((o) => (
          <tr key={o.id} className="border-b border-[var(--border)]/70 transition hover:bg-[var(--primary-soft)]/40">
            <td className="px-3 py-2.5 font-mono text-xs">{o.order_id}</td>
            <td className="px-3 py-2.5">{o.user_id}</td>
            <td className="px-3 py-2.5 text-xs">
              {fmtTime(o.start_ts)}
              <br />
              {fmtTime(o.end_ts)}
            </td>
            <td className="px-3 py-2.5">{o.minutes}</td>
            <td className="px-3 py-2.5">{statusText[o.status] || o.status}</td>
            <td className="px-3 py-2.5 text-xs text-[var(--muted)]">{fmtTime(o.created_at)}</td>
          </tr>
        ))}
      </TableCard>
    </div>
  )
}
