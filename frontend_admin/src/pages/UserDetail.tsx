import { useEffect, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Pager, TableCard } from '@/components/DataTable'
import { PrivateNote } from '@/components/PrivateNote'
import { TagEditor } from '@/components/TagEditor'
import { Button, FieldLabel, Input, PageHeader, Section } from '@/components/ui'
import { api } from '@/lib/api'
import { cachedGet } from '@/lib/query'
import { fmtTime } from '@/lib/utils'

type UserRow = {
  id: number
  nickname: string
  phone: string
  face_status: string
}

type Product = { id: number; kind: string; title: string; enabled: boolean }

type EntItem = {
  id: number
  kind: string
  status: string
  remaining: number
  expire_ts: number | null
  product_title: string
}

type EntDetail = {
  session_remaining?: number
  subscription_expire_ts?: number | null
  subscription_active?: boolean
  course_pack_expire_ts?: number | null
  course_pack_active?: boolean
  items: EntItem[]
}

type Booking = {
  id: number
  user_id: number
  start_ts: number
  end_ts: number
  status: string
  order_id: string
  minutes: number
}

type ProductOrder = {
  id: number
  product_title: string
  kind: string
  amount_fen: number
  status: string
  pay_status: string
  created_at: number
  wx_out_trade_no: string
}

const faceLabel: Record<string, string> = {
  none: '未录入',
  pending: '待审核',
  accepted: '已通过',
  rejected: '未通过',
}

const bookingStatus: Record<string, string> = {
  pending_pay: '待支付',
  pending_confirm: '待确认',
  booked: '已预约',
  active: '进行中',
  done: '完成',
  cancelled: '已取消',
}

const orderStatus: Record<string, string> = {
  pending_pay: '待支付',
  paid: '已支付',
  closed: '已关闭',
  refunded: '已退款',
  void: '已作废',
}

const entStatus: Record<string, string> = {
  active: '有效',
  exhausted: '已用完',
  expired: '已过期',
  voided: '已作废',
}

const selectCls = 'w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm'

function kindLabel(k: string) {
  if (k === 'subscription') return '订阅'
  if (k === 'course_pack') return '课程套餐'
  if (k === 'session_pack') return '天卡'
  return k
}

function dateText(ts: number | null | undefined) {
  if (!ts) return ''
  return new Date(ts * 1000).toLocaleDateString('zh-CN')
}

function fenYuan(fen: number) {
  return `¥${(fen / 100).toFixed(2)}`
}

export function UserDetailPage() {
  const { id = '' } = useParams()
  const userId = Number(id)
  const [user, setUser] = useState<UserRow | null>(null)
  const [detail, setDetail] = useState<EntDetail | null>(null)
  const [products, setProducts] = useState<Product[]>([])
  const [productId, setProductId] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [bookings, setBookings] = useState<Booking[]>([])
  const [bookingTotal, setBookingTotal] = useState(0)
  const [bookingPage, setBookingPage] = useState(1)
  const [orders, setOrders] = useState<ProductOrder[]>([])
  const [orderTotal, setOrderTotal] = useState(0)
  const [orderPage, setOrderPage] = useState(1)

  async function loadEntitlements() {
    const data = await api<EntDetail>(`/api/admin/users/${userId}/entitlements`)
    setDetail({ ...data, items: data.items || [] })
  }

  useEffect(() => {
    if (!Number.isInteger(userId) || userId <= 0) {
      setError('学员不存在')
      return
    }
    let cancelled = false
    setError('')
    setBookingPage(1)
    setOrderPage(1)
    api<{ items: UserRow[] }>(`/api/admin/users?q=${encodeURIComponent(String(userId))}&page_size=50`)
      .then((data) => {
        if (cancelled) return
        setUser(data.items.find((row) => row.id === userId) ?? null)
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : '加载失败')
      })
    api<EntDetail>(`/api/admin/users/${userId}/entitlements`)
      .then((data) => {
        if (!cancelled) setDetail({ ...data, items: data.items || [] })
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : '加载失败')
      })
    cachedGet<{ items: Product[] }>('/api/admin/products')
      .then((data) => {
        if (!cancelled) setProducts(data.items || [])
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [userId])

  useEffect(() => {
    if (!Number.isInteger(userId) || userId <= 0) return
    let cancelled = false
    const params = new URLSearchParams({
      q: String(userId),
      page: String(bookingPage),
      page_size: '10',
      sort: 'start_ts',
      order: 'desc',
    })
    api<{ items: Booking[]; total: number }>(`/api/admin/bookings?${params}`)
      .then((data) => {
        if (cancelled) return
        setBookings(data.items || [])
        setBookingTotal(data.total || 0)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [userId, bookingPage])

  useEffect(() => {
    if (!Number.isInteger(userId) || userId <= 0) return
    let cancelled = false
    const params = new URLSearchParams({
      user_id: String(userId),
      page: String(orderPage),
      page_size: '10',
      sort: 'id',
      order: 'desc',
    })
    api<{ items: ProductOrder[]; total: number }>(`/api/admin/product-orders?${params}`)
      .then((data) => {
        if (cancelled) return
        setOrders(data.items || [])
        setOrderTotal(data.total || 0)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [userId, orderPage])

  async function grant(e: FormEvent) {
    e.preventDefault()
    if (!productId) return
    setBusy(true)
    setError('')
    try {
      await api('/api/admin/entitlements/grant', {
        method: 'POST',
        body: JSON.stringify({ user_id: userId, product_id: Number(productId), note }),
      })
      setNote('')
      setProductId('')
      await loadEntitlements()
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : '开通失败')
    } finally {
      setBusy(false)
    }
  }

  async function revoke(entitlementId: number) {
    if (!confirm('确定取消该权益？将记入操作日志。')) return
    setBusy(true)
    setError('')
    try {
      await api(`/api/admin/entitlements/${entitlementId}/revoke`, { method: 'POST' })
      await loadEntitlements()
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : '取消失败')
    } finally {
      setBusy(false)
    }
  }

  const title = user?.nickname || (id ? `学员 #${id}` : '学员')

  return (
    <div className="space-y-4">
      <PageHeader
        title={title}
        actions={
          <Button variant="outline" asChild>
            <Link to="/users">返回</Link>
          </Button>
        }
      />
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
      <div className="space-y-4">
          <Section title="资料">
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-[var(--muted)]">用户名</dt>
                <dd>{user?.nickname || '—'}</dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">手机</dt>
                <dd>{user?.phone || '—'}</dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">人脸</dt>
                <dd>{user ? faceLabel[user.face_status] || user.face_status : '—'}</dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">天卡剩余</dt>
                <dd>
                  {typeof detail?.session_remaining === 'number' ? `${detail.session_remaining} 天` : '—'}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">订阅</dt>
                <dd>
                  {detail?.subscription_active && detail.subscription_expire_ts
                    ? `至 ${dateText(detail.subscription_expire_ts)}`
                    : '未订阅'}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">课程套餐</dt>
                <dd>
                  {detail?.course_pack_active && detail.course_pack_expire_ts
                    ? `至 ${dateText(detail.course_pack_expire_ts)}`
                    : '未开通'}
                </dd>
              </div>
            </dl>
          </Section>

          <Section title="权益">
            <form className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]" onSubmit={(e) => void grant(e)}>
              <div>
                <FieldLabel>开通商品</FieldLabel>
                <select className={selectCls} value={productId} onChange={(e) => setProductId(e.target.value)} required>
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
                <Input value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder="线下收款 / 补偿" />
              </div>
              <div className="flex items-end">
                <Button type="submit" disabled={busy}>
                  开通
                </Button>
              </div>
            </form>
            <ul className="space-y-2 text-sm">
              {(detail?.items || []).map((it) => (
                <li
                  key={it.id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border)] px-3 py-2"
                >
                  <div>
                    <div>
                      {it.product_title || kindLabel(it.kind)} · {kindLabel(it.kind)} · {entStatus[it.status] || it.status}
                    </div>
                    <div className="text-[var(--muted)]">
                      {it.kind === 'session_pack'
                        ? `剩余 ${it.remaining} 天`
                        : it.expire_ts
                          ? `至 ${dateText(it.expire_ts)}`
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
          </Section>

          <Section title="商品订单">
            <TableCard
              headers={
                <>
                  <th className="px-2 py-2">订单</th>
                  <th className="px-2 py-2">商品</th>
                  <th className="px-2 py-2">金额</th>
                  <th className="px-2 py-2">状态</th>
                  <th className="px-2 py-2">时间</th>
                  <th className="px-2 py-2">操作</th>
                </>
              }
              footer={<Pager page={orderPage} pageSize={10} total={orderTotal} onPage={setOrderPage} />}
            >
              {orders.map((o) => (
                <tr key={o.id} className="border-b border-slate-100">
                  <td className="px-2 py-2">#{o.id}</td>
                  <td className="px-2 py-2">
                    {o.product_title || '—'}
                    <span className="ml-1 text-xs text-[var(--muted)]">{kindLabel(o.kind)}</span>
                  </td>
                  <td className="px-2 py-2">{fenYuan(o.amount_fen)}</td>
                  <td className="px-2 py-2">{orderStatus[o.status] || o.status}</td>
                  <td className="px-2 py-2">{fmtTime(o.created_at)}</td>
                  <td className="px-2 py-2">
                    <Button variant="outline" asChild>
                      <Link to={`/product-orders?q=${o.id}`}>查看</Link>
                    </Button>
                  </td>
                </tr>
              ))}
              {orders.length === 0 ? (
                <tr>
                  <td className="px-2 py-4 text-[var(--muted)]" colSpan={6}>
                    无商品订单
                  </td>
                </tr>
              ) : null}
            </TableCard>
          </Section>

          <Section title="预约">
            <TableCard
              headers={
                <>
                  <th className="px-2 py-2">开始</th>
                  <th className="px-2 py-2">结束</th>
                  <th className="px-2 py-2">时长</th>
                  <th className="px-2 py-2">状态</th>
                  <th className="px-2 py-2">订单</th>
                </>
              }
              footer={<Pager page={bookingPage} pageSize={10} total={bookingTotal} onPage={setBookingPage} />}
            >
              {bookings.map((b) => (
                <tr key={b.id} className="border-b border-slate-100">
                  <td className="px-2 py-2">{fmtTime(b.start_ts)}</td>
                  <td className="px-2 py-2">{fmtTime(b.end_ts)}</td>
                  <td className="px-2 py-2">{b.minutes} 分</td>
                  <td className="px-2 py-2">{bookingStatus[b.status] || b.status}</td>
                  <td className="px-2 py-2 font-mono text-xs">{b.order_id || '—'}</td>
                </tr>
              ))}
              {bookings.length === 0 ? (
                <tr>
                  <td className="px-2 py-4 text-[var(--muted)]" colSpan={5}>
                    无预约
                  </td>
                </tr>
              ) : null}
            </TableCard>
          </Section>
          {Number.isInteger(userId) && userId > 0 ? (
            <>
              <TagEditor subject="user" id={userId} />
              <PrivateNote subject="user" id={userId} />
            </>
          ) : null}
      </div>
    </div>
  )
}
