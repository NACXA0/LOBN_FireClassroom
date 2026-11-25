import { useEffect, useState, type FormEvent } from 'react'
import { Pager, SortTh, TableCard, Toolbar } from '@/components/DataTable'
import { Button, FieldLabel, Input, Modal } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'
import { fmtTime } from '@/lib/utils'

type Voucher = {
  id: number
  code: string
  platform: string
  status: string
  minutes: number
  session: boolean
  product_id: number | null
  grant_kind: string
  bound_user_id: number | null
  created_at: number
}

type Product = { id: number; title: string; kind: string }

export function VouchersPage() {
  const list = usePagedList<Voucher>('/api/admin/vouchers', { key: 'id', order: 'desc' })
  const [open, setOpen] = useState(false)
  const [code, setCode] = useState('')
  const [productId, setProductId] = useState('')
  const [grantKind, setGrantKind] = useState<'product' | 'trial_once'>('product')
  const [products, setProducts] = useState<Product[]>([])

  useEffect(() => {
    api<{ items: Product[] }>('/api/admin/products')
      .then((d) => setProducts(d.items || []))
      .catch(() => {})
  }, [])

  async function create(e: FormEvent) {
    e.preventDefault()
    await api('/api/admin/vouchers', {
      method: 'POST',
      body: JSON.stringify({
        code,
        platform: 'self',
        minutes: 0,
        grant_kind: grantKind,
        product_id: grantKind === 'product' && productId ? Number(productId) : null,
      }),
    })
    setOpen(false)
    setCode('')
    await list.reload()
  }

  async function voidVoucher(id: number) {
    await api(`/api/admin/vouchers/${id}/void`, { method: 'POST' })
    await list.reload()
  }

  if (list.error) return <p className="text-red-600">{list.error}</p>

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">自建券</h1>
          <p className="text-sm text-slate-500">绑定商品或单次体验；核销发权益，不加分钟。</p>
        </div>
        <Button onClick={() => setOpen(true)}>新建</Button>
      </div>
      <Toolbar q={list.q} onQ={(v) => { list.setQ(v); list.setPage(1) }} placeholder="券码">
        <select
          className="rounded-md border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={list.filters.status || ''}
          onChange={(e) => list.setFilter('status', e.target.value)}
        >
          <option value="">全部状态</option>
          <option value="unused">unused</option>
          <option value="used">used</option>
          <option value="voided">voided</option>
        </select>
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="码" col="code" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">商品</th>
            <SortTh label="状态" col="status" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">绑定学员</th>
            <SortTh label="创建" col="created_at" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">操作</th>
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((v) => (
          <tr key={v.id} className="border-b border-slate-100">
            <td className="px-2 py-2 font-mono text-xs">{v.code}</td>
            <td className="px-2 py-2">
              {v.grant_kind === 'trial_once'
                ? '单次体验'
                : v.product_id
                  ? `#${v.product_id}`
                  : v.minutes
                    ? `${v.minutes}分钟(遗留)`
                    : '—'}
            </td>
            <td className="px-2 py-2">{v.status}</td>
            <td className="px-2 py-2">{v.bound_user_id ?? '—'}</td>
            <td className="px-2 py-2">{fmtTime(v.created_at)}</td>
            <td className="px-2 py-2">
              {v.status === 'unused' ? (
                <button type="button" className="text-red-600" onClick={() => void voidVoucher(v.id)}>
                  作废
                </button>
              ) : (
                '—'
              )}
            </td>
          </tr>
        ))}
      </TableCard>
      <Modal open={open} onOpenChange={setOpen} title="新建自建券">
        <form className="space-y-3" onSubmit={(e) => void create(e)}>
          <div>
            <FieldLabel>券码</FieldLabel>
            <Input value={code} onChange={(e) => setCode(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>类型</FieldLabel>
            <select
              className="w-full rounded-md border border-[var(--border)] px-3 py-2 text-sm"
              value={grantKind}
              onChange={(e) => setGrantKind(e.target.value as 'product' | 'trial_once')}
            >
              <option value="product">绑定商品</option>
              <option value="trial_once">单次体验</option>
            </select>
          </div>
          {grantKind === 'product' ? (
            <div>
              <FieldLabel>商品</FieldLabel>
              <select
                className="w-full rounded-md border border-[var(--border)] px-3 py-2 text-sm"
                value={productId}
                onChange={(e) => setProductId(e.target.value)}
                required
              >
                <option value="">选择</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}（{p.kind}）
                  </option>
                ))}
              </select>
            </div>
          ) : null}
          <Button type="submit" className="w-full">
            创建
          </Button>
        </form>
      </Modal>
    </div>
  )
}
