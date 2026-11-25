import { useEffect, useState, type FormEvent } from 'react'
import { Pager, SortTh, TableCard, Toolbar } from '@/components/DataTable'
import { Button, FieldLabel, Input, Modal } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'

type UserRow = {
  id: number
  nickname: string
  phone: string
  face_status: string
  balance_minutes: number
  frozen_minutes: number
}

type Product = {
  id: number
  kind: string
  title: string
  enabled: boolean
}

type EntItem = {
  id: number
  kind: string
  status: string
  remaining: number
  expire_ts: number | null
  product_title: string
}

type EntDetail = {
  session_remaining: number
  subscription_expire_ts: number | null
  subscription_active: boolean
  course_pack_expire_ts: number | null
  course_pack_active: boolean
  items: EntItem[]
}

function kindLabel(k: string) {
  if (k === 'subscription') return '订阅'
  if (k === 'course_pack') return '课程套餐'
  if (k === 'session_pack') return '次卡'
  return k
}

export function UsersPage() {
  const list = usePagedList<UserRow>('/api/admin/users', { key: 'id', order: 'desc' })
  const [target, setTarget] = useState<UserRow | null>(null)
  const [detail, setDetail] = useState<EntDetail | null>(null)
  const [products, setProducts] = useState<Product[]>([])
  const [productId, setProductId] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => {
    void api<{ items: Product[] }>('/api/admin/products').then((d) => setProducts(d.items || []))
  }, [])

  async function openEnt(u: UserRow) {
    setTarget(u)
    setErr('')
    setNote('')
    setProductId('')
    const d = await api<EntDetail>(`/api/admin/users/${u.id}/entitlements`)
    setDetail(d)
  }

  async function grant(e: FormEvent) {
    e.preventDefault()
    if (!target || !productId) return
    setBusy(true)
    setErr('')
    try {
      await api('/api/admin/entitlements/grant', {
        method: 'POST',
        body: JSON.stringify({
          user_id: target.id,
          product_id: Number(productId),
          note,
        }),
      })
      const d = await api<EntDetail>(`/api/admin/users/${target.id}/entitlements`)
      setDetail(d)
      setNote('')
      await list.reload()
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : '开通失败')
    } finally {
      setBusy(false)
    }
  }

  async function revoke(id: number) {
    if (!target) return
    if (!confirm('确定取消该权益？将记入操作日志。')) return
    setBusy(true)
    try {
      await api(`/api/admin/entitlements/${id}/revoke`, { method: 'POST' })
      const d = await api<EntDetail>(`/api/admin/users/${target.id}/entitlements`)
      setDetail(d)
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : '取消失败')
    } finally {
      setBusy(false)
    }
  }

  if (list.error) return <p className="text-red-600">{list.error}</p>

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">学员</h1>
      <p className="text-sm text-slate-500">
        手动开通/取消次卡、订阅、课程套餐，全部写入操作日志。人脸状态只展示。
      </p>
      <Toolbar q={list.q} onQ={(v) => { list.setQ(v); list.setPage(1) }} placeholder="ID / 昵称 / 手机">
        <select
          className="rounded-md border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={list.filters.face_status || ''}
          onChange={(e) => list.setFilter('face_status', e.target.value)}
        >
          <option value="">全部人脸状态</option>
          <option value="none">none</option>
          <option value="pending">pending</option>
          <option value="accepted">accepted</option>
          <option value="rejected">rejected</option>
        </select>
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="ID" col="id" sort={list.sort} onSort={list.onSort} />
            <SortTh label="昵称" col="nickname" sort={list.sort} onSort={list.onSort} />
            <SortTh label="人脸" col="face_status" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">余额分</th>
            <th className="px-2 py-2">冻结分</th>
            <th className="px-2 py-2">操作</th>
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((u) => (
          <tr key={u.id} className="border-b border-slate-100">
            <td className="px-2 py-2">{u.id}</td>
            <td className="px-2 py-2">{u.nickname || '—'}</td>
            <td className="px-2 py-2">{u.face_status}</td>
            <td className="px-2 py-2">{u.balance_minutes}</td>
            <td className="px-2 py-2">{u.frozen_minutes}</td>
            <td className="px-2 py-2">
              <Button variant="outline" onClick={() => void openEnt(u)}>
                权益
              </Button>
            </td>
          </tr>
        ))}
      </TableCard>

      <Modal open={!!target} onOpenChange={(o) => !o && setTarget(null)} title="学员权益">
        <div className="space-y-4">
          <p className="text-sm text-slate-600">
            学员 #{target?.id} {target?.nickname}
          </p>
          {detail ? (
            <div className="rounded-md bg-slate-50 px-3 py-2 text-sm">
              <div>次卡剩余：{detail.session_remaining}</div>
              <div>
                订阅：
                {detail.subscription_active && detail.subscription_expire_ts
                  ? `至 ${new Date(detail.subscription_expire_ts * 1000).toLocaleDateString()}`
                  : '未订阅'}
              </div>
              <div>
                课程套餐：
                {detail.course_pack_active && detail.course_pack_expire_ts
                  ? `至 ${new Date(detail.course_pack_expire_ts * 1000).toLocaleDateString()}`
                  : '未开通'}
              </div>
            </div>
          ) : null}

          <form className="space-y-3" onSubmit={(e) => void grant(e)}>
            <div>
              <FieldLabel>开通商品</FieldLabel>
              <select
                className="w-full rounded-md border border-[var(--border)] px-3 py-2 text-sm"
                value={productId}
                onChange={(e) => setProductId(e.target.value)}
                required
              >
                <option value="">选择商品</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}（{kindLabel(p.kind)}）{p.enabled ? '' : '·下架'}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <FieldLabel>备注</FieldLabel>
              <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="线下收款 / 补偿" />
            </div>
            {err ? <p className="text-sm text-red-600">{err}</p> : null}
            <Button type="submit" className="w-full" disabled={busy}>
              开通并记日志
            </Button>
          </form>

          <div className="space-y-2">
            <div className="text-sm font-medium">权益明细</div>
            <ul className="max-h-56 space-y-2 overflow-y-auto text-sm">
              {(detail?.items || []).map((it) => (
                <li
                  key={it.id}
                  className="flex items-center justify-between gap-2 rounded border border-[var(--border)] px-2 py-2"
                >
                  <div>
                    <div>
                      {it.product_title} · {kindLabel(it.kind)} · {it.status}
                    </div>
                    <div className="text-[var(--muted)]">
                      {it.kind === 'session_pack'
                        ? `剩余 ${it.remaining}`
                        : it.expire_ts
                          ? `至 ${new Date(it.expire_ts * 1000).toLocaleDateString()}`
                          : ''}
                    </div>
                  </div>
                  {it.status === 'active' ? (
                    <Button variant="outline" disabled={busy} onClick={() => void revoke(it.id)}>
                      取消
                    </Button>
                  ) : null}
                </li>
              ))}
              {!detail?.items?.length ? <li className="text-[var(--muted)]">暂无权益</li> : null}
            </ul>
          </div>
        </div>
      </Modal>
    </div>
  )
}
