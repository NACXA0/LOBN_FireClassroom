import { useState } from 'react'
import { FilterSelect, Pager, SortTh, TableCard, TableEmpty, Toolbar } from '@/components/DataTable'
import { TagCell, useTagMap } from '@/components/TagEditor'
import { Button, PageHeader } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'
import { fmtTime } from '@/lib/utils'

type Invoice = {
  id: number
  order_id: string
  title: string
  tax_no: string
  status: string
  created_at: number
}

const invoiceText: Record<string, string> = {
  requested: '待开票',
  issued: '已开',
  rejected: '已驳回',
}

export function InvoicesPage() {
  const invoices = usePagedList<Invoice>('/api/admin/invoices', { key: 'id', order: 'desc' })
  const tagMap = useTagMap('invoice', invoices.items.map((x) => x.id))
  const [invBusy, setInvBusy] = useState<number | null>(null)

  async function markInvoice(id: number, status: 'issued' | 'rejected') {
    setInvBusy(id)
    try {
      await api(`/api/admin/invoices/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      })
      await invoices.reload()
    } finally {
      setInvBusy(null)
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader title="发票" description="处理开票申请。" />
      <Toolbar
        q={invoices.q}
        onQ={(v) => {
          invoices.setQ(v)
          invoices.setPage(1)
        }}
        placeholder="订单号 / 抬头"
        onRefresh={() => void invoices.reload()}
        refreshing={invoices.loading}
      >
        <FilterSelect
          value={invoices.filters.status || ''}
          onChange={(e) => invoices.setFilter('status', e.target.value)}
        >
          <option value="">全部状态</option>
          {Object.entries(invoiceText).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </FilterSelect>
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="订单" col="order_id" sort={invoices.sort} onSort={invoices.onSort} />
            <SortTh label="抬头" col="title" sort={invoices.sort} onSort={invoices.onSort} />
            <th className="px-3 py-2 font-medium">税号</th>
            <SortTh label="状态" col="status" sort={invoices.sort} onSort={invoices.onSort} />
            <SortTh label="创建" col="created_at" sort={invoices.sort} onSort={invoices.onSort} />
            <th className="px-3 py-2 font-medium">标签</th>
            <th className="px-3 py-2 font-medium">操作</th>
          </>
        }
        footer={
          <Pager
            page={invoices.page}
            pageSize={invoices.pageSize}
            total={invoices.total}
            onPage={invoices.setPage}
          />
        }
      >
        {invoices.items.map((inv) => (
          <tr key={inv.id} className="border-b border-[var(--border)]/70">
            <td className="px-3 py-2.5 font-mono text-xs">{inv.order_id}</td>
            <td className="px-3 py-2.5">{inv.title}</td>
            <td className="px-3 py-2.5 text-xs">{inv.tax_no || '—'}</td>
            <td className="px-3 py-2.5">{invoiceText[inv.status] || inv.status}</td>
            <td className="px-3 py-2.5 text-xs text-[var(--muted)]">{fmtTime(inv.created_at)}</td>
            <td className="px-3 py-2.5">
              <TagCell subject="invoice" id={inv.id} tags={tagMap.map[String(inv.id)]} onChange={(id, tags) => tagMap.setFor(id, tags)} />
            </td>
            <td className="px-3 py-2.5">
              {inv.status === 'requested' ? (
                <div className="flex gap-2">
                  <Button disabled={invBusy !== null} onClick={() => void markInvoice(inv.id, 'issued')}>
                    已开
                  </Button>
                  <Button
                    variant="outline"
                    disabled={invBusy !== null}
                    onClick={() => void markInvoice(inv.id, 'rejected')}
                  >
                    驳回
                  </Button>
                </div>
              ) : (
                <span className="text-xs text-[var(--muted)]">—</span>
              )}
            </td>
          </tr>
        ))}
        {!invoices.items.length ? (
          <TableEmpty colSpan={7} loading={invoices.loading} error={invoices.error} empty="暂无申请" />
        ) : null}
      </TableCard>
    </div>
  )
}
