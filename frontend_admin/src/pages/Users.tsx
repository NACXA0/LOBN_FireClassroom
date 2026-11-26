import { useEffect, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Pager, SortTh, TableCard, Toolbar } from '@/components/DataTable'
import { Drawer } from '@/components/Drawer'
import { NoteCell } from '@/components/NoteCell'
import { PrivateNote } from '@/components/PrivateNote'
import { TagCell, TagEditor, useTagMap } from '@/components/TagEditor'
import { Button, FieldLabel, Input, PageHeader, Segmented } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'
import { cachedGet } from '@/lib/query'

type UserRow = {
  id: number
  nickname: string
  phone: string
  face_status: string
  balance_minutes: number
  frozen_minutes: number
  session_remaining?: number
  subscription_active?: boolean
  subscription_expire_ts?: number | null
}

type Product = {
  id: number
  kind: string
  title: string
  enabled: boolean
}

type EntDetail = {
  session_remaining?: number
  subscription_expire_ts?: number | null
  subscription_active?: boolean
  course_pack_expire_ts?: number | null
  course_pack_active?: boolean
}

const faceLabel: Record<string, string> = {
  none: '未录入',
  pending: '待审核',
  accepted: '已通过',
  rejected: '未通过',
}

function kindLabel(k: string) {
  if (k === 'subscription') return '订阅'
  if (k === 'course_pack') return '课程套餐'
  if (k === 'session_pack') return '天卡'
  return k
}

function dayPassCell(u: UserRow) {
  if (typeof u.session_remaining === 'number') return `${u.session_remaining} 天`
  return '—'
}

function subCell(u: UserRow) {
  if (u.subscription_active && u.subscription_expire_ts) {
    return `至 ${new Date(u.subscription_expire_ts * 1000).toLocaleDateString('zh-CN')}`
  }
  if (u.subscription_active === false) return '未订阅'
  return '—'
}

function dateText(ts: number | null | undefined) {
  if (!ts) return ''
  return new Date(ts * 1000).toLocaleDateString('zh-CN')
}

const selectCls = 'w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm'

export function UsersPage() {
  const list = usePagedList<UserRow>('/api/admin/users', { key: 'id', order: 'desc' })
  const [params, setParams] = useSearchParams()
  const peekRaw = params.get('peek')
  const peekId = peekRaw && Number.isInteger(Number(peekRaw)) && Number(peekRaw) > 0 ? Number(peekRaw) : null
  const [flags, setFlags] = useState<Set<number>>(new Set())
  const [detail, setDetail] = useState<EntDetail | null>(null)
  const [products, setProducts] = useState<Product[]>([])
  const [productId, setProductId] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const peekUser = list.items.find((u) => u.id === peekId) ?? null
  const tagMap = useTagMap(
    'user',
    list.items.map((u) => u.id),
  )

  useEffect(() => {
    cachedGet<{ items: Product[] }>('/api/admin/products')
      .then((d) => setProducts(d.items || []))
      .catch(() => {})
  }, [])

  useEffect(() => {
    const ids = list.items.map((u) => u.id)
    if (!ids.length) {
      setFlags(new Set())
      return
    }
    let cancelled = false
    api<{ ids: number[] }>('/api/admin/private-notes/user/flags', {
      method: 'POST',
      body: JSON.stringify({ ids }),
    })
      .then((d) => {
        if (!cancelled) setFlags(new Set(d.ids || []))
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [list.items])

  useEffect(() => {
    if (peekId == null) {
      setDetail(null)
      return
    }
    let cancelled = false
    setErr('')
    setNote('')
    setProductId('')
    api<EntDetail>(`/api/admin/users/${peekId}/entitlements`)
      .then((d) => {
        if (!cancelled) setDetail(d)
      })
      .catch((e) => {
        if (!cancelled) setErr(e instanceof Error ? e.message : '加载失败')
      })
    return () => {
      cancelled = true
    }
  }, [peekId])

  function openPeek(id: number) {
    const next = new URLSearchParams(params)
    next.set('peek', String(id))
    setParams(next, { replace: true })
  }

  function closePeek() {
    const next = new URLSearchParams(params)
    next.delete('peek')
    setParams(next, { replace: true })
  }

  async function grant(e: FormEvent) {
    e.preventDefault()
    if (peekId == null || !productId) return
    setBusy(true)
    setErr('')
    try {
      await api('/api/admin/entitlements/grant', {
        method: 'POST',
        body: JSON.stringify({ user_id: peekId, product_id: Number(productId), note }),
      })
      setDetail(await api<EntDetail>(`/api/admin/users/${peekId}/entitlements`))
      setNote('')
      setProductId('')
      await list.reload()
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : '开通失败')
    } finally {
      setBusy(false)
    }
  }

  if (list.error) return <p className="text-red-600">{list.error}</p>

  return (
    <div className="space-y-4">
      <PageHeader title="学员" />
      <Toolbar
        q={list.q}
        onQ={(v) => {
          list.setQ(v)
          list.setPage(1)
        }}
        placeholder="ID / 昵称 / 手机"
        onRefresh={() => void list.reload()}
        refreshing={list.loading}
      >
        <Segmented
          value={list.filters.face_status || ''}
          onChange={(v) => list.setFilter('face_status', v)}
          options={[
            { value: '', label: '全部' },
            { value: 'none', label: '未录入' },
            { value: 'pending', label: '待审' },
            { value: 'accepted', label: '通过' },
            { value: 'rejected', label: '未过' },
          ]}
        />
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="用户名" col="nickname" sort={list.sort} onSort={list.onSort} />
            <SortTh label="人脸" col="face_status" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">天卡剩余</th>
            <th className="px-2 py-2">订阅</th>
            <th className="px-2 py-2">标签</th>
            <th className="px-2 py-2">备注</th>
            <th className="px-2 py-2">操作</th>
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((u) => (
          <tr
            key={u.id}
            className="cursor-pointer border-b border-slate-100 hover:bg-[var(--primary-soft)]/40"
            onClick={() => openPeek(u.id)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') openPeek(u.id)
            }}
            tabIndex={0}
          >
            <td className="px-2 py-2">{u.nickname || '—'}</td>
            <td className="px-2 py-2">{faceLabel[u.face_status] || u.face_status}</td>
            <td className="px-2 py-2">{dayPassCell(u)}</td>
            <td className="px-2 py-2">{subCell(u)}</td>
            <td className="px-2 py-2">
              <TagCell
                subject="user"
                id={u.id}
                tags={tagMap.map[String(u.id)]}
                onChange={(id, tags) => tagMap.setFor(id, tags)}
              />
            </td>
            <td className="px-2 py-2">
              <NoteCell
                subject="user"
                id={u.id}
                flagged={flags.has(u.id)}
                onFlagChange={(id, has) => {
                  setFlags((prev) => {
                    const next = new Set(prev)
                    if (has) next.add(id)
                    else next.delete(id)
                    return next
                  })
                }}
              />
            </td>
            <td className="px-2 py-2" onClick={(e) => e.stopPropagation()}>
              <Button variant="outline" asChild>
                <Link to={`/users/${u.id}`}>详情</Link>
              </Button>
            </td>
          </tr>
        ))}
      </TableCard>

      <Drawer
        open={peekId != null}
        onOpenChange={(open) => {
          if (!open) closePeek()
        }}
        title={peekUser?.nickname || (peekId != null ? `学员 #${peekId}` : '学员')}
        footer={
          peekId != null ? (
            <Button variant="outline" asChild>
              <Link to={`/users/${peekId}`}>档案</Link>
            </Button>
          ) : null
        }
      >
        <div className="space-y-4">
          {detail ? (
            <div className="rounded-lg bg-[var(--bg)] px-3 py-2 text-sm">
              <div>
                天卡剩余：
                {typeof detail.session_remaining === 'number' ? `${detail.session_remaining} 天` : '—'}
              </div>
              <div>
                订阅：
                {detail.subscription_active && detail.subscription_expire_ts
                  ? `至 ${dateText(detail.subscription_expire_ts)}`
                  : '未订阅'}
              </div>
              <div>
                课程套餐：
                {detail.course_pack_active && detail.course_pack_expire_ts
                  ? `至 ${dateText(detail.course_pack_expire_ts)}`
                  : '未开通'}
              </div>
            </div>
          ) : (
            <p className="text-sm text-[var(--muted)]">{err ? '' : '加载中…'}</p>
          )}

          <form className="space-y-3" onSubmit={(e) => void grant(e)}>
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
            {err ? <p className="text-sm text-red-600">{err}</p> : null}
            <Button type="submit" className="w-full" disabled={busy || peekId == null}>
              开通
            </Button>
          </form>

          {peekId != null ? (
            <>
              <TagEditor
                subject="user"
                id={peekId}
                compact
                onChange={(tags) => tagMap.setFor(peekId, tags)}
              />
              <PrivateNote
                subject="user"
                id={peekId}
                compact
                onSaved={(has) => {
                  setFlags((prev) => {
                    const next = new Set(prev)
                    if (has) next.add(peekId)
                    else next.delete(peekId)
                    return next
                  })
                }}
              />
            </>
          ) : null}
        </div>
      </Drawer>
    </div>
  )
}
