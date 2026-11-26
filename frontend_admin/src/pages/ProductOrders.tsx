import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { FilterSelect, Pager, SortTh, TableCard, TableEmpty, Toolbar } from '@/components/DataTable'
import { Drawer } from '@/components/Drawer'
import { TagCell, TagEditor, useTagMap } from '@/components/TagEditor'
import { Button, FieldLabel, Input, PageHeader } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'
import { fmtTime } from '@/lib/utils'

type RefundBrief = {
  id: number
  status: string
  approved_fen: number | null
  requested_fen: number
  reason?: string
  staff_note?: string
  error?: string
  created_at?: number
}

type ProductOrder = {
  id: number
  product_id: number
  product_title: string
  kind: string
  amount_fen: number
  refunded_fen: number
  status: string
  pay_status: string
  source: string
  wx_out_trade_no: string
  entitlement_granted: boolean
  created_at: number
  paid_at: number | null
  user_nickname?: string
  user_id?: number
  refunds?: RefundBrief[]
  entitlements?: { id: number; kind: string; status: string; remaining: number; expire_ts: number }[]
}

const statusText: Record<string, string> = {
  pending_pay: '待支付',
  paid: '已支付',
  closed: '已关闭',
  refunded: '已退款',
  void: '已作废',
}

const payText: Record<string, string> = {
  unpaid: '未付',
  paying: '支付中',
  paid: '已付',
  refunded: '已退',
  partial_refund: '部分退',
}

const refundText: Record<string, string> = {
  requested: '待审核',
  approved: '已批准',
  rejected: '已驳回',
  processing: '退款中',
  succeeded: '已退款',
  failed: '失败',
}

function fenYuan(fen: number) {
  return `¥${(fen / 100).toFixed(2)}`
}

export function ProductOrdersPage() {
  const [params] = useSearchParams()
  const list = usePagedList<ProductOrder>('/api/admin/product-orders', { key: 'id', order: 'desc' })
  const tagMap = useTagMap(
    'order',
    list.items.map((o) => o.id),
  )
  const [active, setActive] = useState<ProductOrder | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [decideBusy, setDecideBusy] = useState<number | null>(null)
  const [approveFen, setApproveFen] = useState('')
  const [note, setNote] = useState('')
  const [decideError, setDecideError] = useState('')

  useEffect(() => {
    const q = params.get('q')
    if (q) {
      list.setQ(q)
      list.setPage(1)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- seed from URL once when q present
  }, [params])

  async function openDetail(row: ProductOrder) {
    setActive(row)
    setApproveFen('')
    setNote('')
    setDecideError('')
    setDetailLoading(true)
    try {
      const d = await api<ProductOrder>(`/api/admin/product-orders/${row.id}`)
      setActive(d)
      const pending = (d.refunds || []).find((r) => r.status === 'requested' || r.status === 'failed')
      if (pending) setApproveFen(String(((pending.approved_fen ?? pending.requested_fen) || 0) / 100))
    } catch {
      /* keep list row */
    } finally {
      setDetailLoading(false)
    }
  }

  async function decide(refundId: number, action: 'approve' | 'reject') {
    setDecideBusy(refundId)
    setDecideError('')
    try {
      const body: { action: string; note: string; approved_fen?: number } = { action, note }
      if (action === 'approve' && approveFen.trim()) {
        body.approved_fen = Math.round(Number(approveFen) * 100)
      }
      await api(`/api/admin/refunds/${refundId}/decide`, {
        method: 'POST',
        body: JSON.stringify(body),
      })
      if (active) await openDetail(active)
      await list.reload()
    } catch (e) {
      setDecideError(e instanceof Error ? e.message : '操作失败')
    } finally {
      setDecideBusy(null)
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader title="商品订单" description="天卡 / 订阅等商品订单与退款审核。" />
      <Toolbar
        q={list.q}
        onQ={(v) => {
          list.setQ(v)
          list.setPage(1)
        }}
        placeholder="订单号 / 学员"
        onRefresh={() => void list.reload()}
        refreshing={list.loading}
      >
        <FilterSelect value={list.filters.status || ''} onChange={(e) => list.setFilter('status', e.target.value)}>
          <option value="">订单状态</option>
          {Object.entries(statusText).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </FilterSelect>
        <FilterSelect
          value={list.filters.pay_status || ''}
          onChange={(e) => list.setFilter('pay_status', e.target.value)}
        >
          <option value="">支付状态</option>
          {Object.entries(payText).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </FilterSelect>
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="ID" col="id" sort={list.sort} onSort={list.onSort} />
            <th className="px-3 py-2 font-medium">商品</th>
            <th className="px-3 py-2 font-medium">学员</th>
            <SortTh label="金额" col="amount_fen" sort={list.sort} onSort={list.onSort} />
            <SortTh label="状态" col="status" sort={list.sort} onSort={list.onSort} />
            <SortTh label="创建" col="created_at" sort={list.sort} onSort={list.onSort} />
            <th className="px-3 py-2 font-medium">标签</th>
            <th className="px-3 py-2 font-medium">操作</th>
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((o) => (
          <tr
            key={o.id}
            className="cursor-pointer border-b border-[var(--border)]/70 transition hover:bg-[var(--primary-soft)]/40"
            onClick={() => void openDetail(o)}
          >
            <td className="px-3 py-2.5 font-mono text-xs">{o.id}</td>
            <td className="px-3 py-2.5">
              <div className="text-sm">{o.product_title || '—'}</div>
              <div className="text-xs text-[var(--muted)]">{o.kind}</div>
            </td>
            <td className="px-3 py-2.5 text-sm">
              {o.user_id ? (
                <Link
                  className="text-[var(--primary)] underline"
                  to={`/users/${o.user_id}`}
                  onClick={(e) => e.stopPropagation()}
                >
                  {o.user_nickname || `#${o.user_id}`}
                </Link>
              ) : (
                o.user_nickname || '—'
              )}
              {(o.refunds || []).some((r) => r.status === 'requested') ? (
                <span className="ml-1 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800">退款</span>
              ) : null}
            </td>
            <td className="px-3 py-2.5">{fenYuan(o.amount_fen)}</td>
            <td className="px-3 py-2.5 text-sm">
              {statusText[o.status] || o.status}
              <div className="text-xs text-[var(--muted)]">{payText[o.pay_status] || o.pay_status}</div>
            </td>
            <td className="px-3 py-2.5 text-xs text-[var(--muted)]">{fmtTime(o.created_at)}</td>
            <td className="px-3 py-2.5">
              <TagCell
                subject="order"
                id={o.id}
                tags={tagMap.map[String(o.id)]}
                onChange={(id, tags) => tagMap.setFor(id, tags)}
              />
            </td>
            <td className="px-3 py-2.5" onClick={(e) => e.stopPropagation()}>
              <Button variant="outline" onClick={() => void openDetail(o)}>
                详情
              </Button>
            </td>
          </tr>
        ))}
        {!list.items.length ? (
          <TableEmpty colSpan={8} loading={list.loading} error={list.error} empty="暂无商品订单" />
        ) : null}
      </TableCard>

      <Drawer
        open={!!active}
        onOpenChange={(next) => {
          if (!next) setActive(null)
        }}
        title={active ? `订单 #${active.id}` : '订单详情'}
      >
        {active ? (
          <div className="space-y-4 text-sm">
            {detailLoading ? <p className="text-[var(--muted)]">加载中…</p> : null}
            <dl className="space-y-2">
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--muted)]">商品</dt>
                <dd>{active.product_title || '—'}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--muted)]">学员</dt>
                <dd>
                  {active.user_nickname || '—'}
                  {active.user_id != null ? ` (#${active.user_id})` : ''}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--muted)]">金额</dt>
                <dd>
                  {fenYuan(active.amount_fen)}
                  {active.refunded_fen ? (
                    <span className="ml-1 text-xs text-[var(--muted)]">已退 {fenYuan(active.refunded_fen)}</span>
                  ) : null}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--muted)]">状态</dt>
                <dd>
                  {statusText[active.status] || active.status} · {payText[active.pay_status] || active.pay_status}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--muted)]">商户单号</dt>
                <dd className="font-mono text-xs">{active.wx_out_trade_no || '—'}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--muted)]">创建</dt>
                <dd className="text-xs">{fmtTime(active.created_at)}</dd>
              </div>
              {active.paid_at ? (
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--muted)]">支付</dt>
                  <dd className="text-xs">{fmtTime(active.paid_at)}</dd>
                </div>
              ) : null}
            </dl>

            {(active.entitlements || []).length > 0 ? (
              <div>
                <h3 className="mb-2 font-medium">权益</h3>
                <ul className="space-y-1 text-xs">
                  {active.entitlements!.map((e) => (
                    <li key={e.id} className="rounded-lg border border-[var(--border)] px-2 py-1.5">
                      {e.kind} · {e.status}
                      {e.remaining != null ? ` · 剩余 ${e.remaining}` : ''}
                      {e.expire_ts ? ` · 至 ${fmtTime(e.expire_ts)}` : ''}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            <div>
              <h3 className="mb-2 font-medium">退款</h3>
              {(active.refunds || []).length === 0 ? (
                <p className="text-xs text-[var(--muted)]">无退款申请</p>
              ) : (
                <ul className="space-y-3">
                  {active.refunds!.map((r) => {
                    const canDecide = r.status === 'requested' || r.status === 'failed'
                    return (
                      <li key={r.id} className="rounded-lg border border-[var(--border)] p-3">
                        <div className="flex justify-between gap-2">
                          <span>#{r.id}</span>
                          <span>{refundText[r.status] || r.status}</span>
                        </div>
                        <div className="mt-1 text-xs text-[var(--muted)]">
                          申请 {fenYuan(r.requested_fen)}
                          {r.approved_fen != null ? ` · 批准 ${fenYuan(r.approved_fen)}` : ''}
                        </div>
                        {r.reason ? <p className="mt-1 text-xs">原因：{r.reason}</p> : null}
                        {r.error ? <p className="mt-1 text-xs text-red-600">{r.error}</p> : null}
                        {canDecide ? (
                          <div className="mt-3 space-y-2 border-t border-[var(--border)] pt-3">
                            <div>
                              <FieldLabel>批准金额（元）</FieldLabel>
                              <Input
                                type="number"
                                min={0}
                                step="0.01"
                                value={approveFen}
                                onChange={(e) => setApproveFen(e.target.value)}
                              />
                            </div>
                            <div>
                              <FieldLabel>备注</FieldLabel>
                              <Input value={note} onChange={(e) => setNote(e.target.value)} />
                            </div>
                            {decideError ? <p className="text-xs text-red-600">{decideError}</p> : null}
                            <div className="flex gap-2">
                              <Button
                                disabled={decideBusy !== null}
                                onClick={() => void decide(r.id, 'approve')}
                              >
                                {decideBusy === r.id ? '处理中…' : '批准'}
                              </Button>
                              <Button
                                variant="outline"
                                disabled={decideBusy !== null}
                                onClick={() => void decide(r.id, 'reject')}
                              >
                                驳回
                              </Button>
                            </div>
                          </div>
                        ) : null}
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>
            <TagEditor
              subject="order"
              id={active.id}
              compact
              onChange={(tags) => tagMap.setFor(active.id, tags)}
            />
          </div>
        ) : null}
      </Drawer>
    </div>
  )
}
