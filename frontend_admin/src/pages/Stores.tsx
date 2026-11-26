import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { FilterSelect, Pager, SortTh, TableCard, TableEmpty, Toolbar, nextSort, type SortState } from '@/components/DataTable'
import { TagCell, useTagMap } from '@/components/TagEditor'
import { Button, FieldLabel, Input, Modal, PageHeader, Segmented } from '@/components/ui'
import { api } from '@/lib/api'
import { useStore } from '@/lib/storeContext'
import { cn } from '@/lib/utils'

type StoreRow = {
  id: number
  name: string
  address_short: string
  has_gate: boolean
  has_inner: boolean
  enabled: boolean
  center_online?: boolean
  has_manager?: boolean
  hot_persons?: number
  bookings_7d?: number[]
  bookings_today?: number
}

const PAGE_SIZE = 20

function SparkBars({ series }: { series: number[] }) {
  const vals = series.length ? series : [0]
  const max = Math.max(1, ...vals)
  return (
    <div className="flex h-7 items-end gap-0.5" title={`近7日预约 ${vals.join(',')}`} aria-hidden>
      {vals.map((n, i) => (
        <span
          key={i}
          className="w-1.5 rounded-sm bg-[var(--primary)]/70"
          style={{ height: `${Math.max(12, Math.round((n / max) * 100))}%` }}
        />
      ))}
    </div>
  )
}

function StatusDots({ s }: { s: StoreRow }) {
  const online = !!s.center_online
  const mgr = !!s.has_manager
  return (
    <div className="flex flex-col gap-1 text-xs">
      <span className="inline-flex items-center gap-1.5">
        <span className={cn('h-2 w-2 rounded-full', online ? 'bg-emerald-500' : 'bg-slate-300')} />
        {online ? (s.hot_persons ? `在线 · ${s.hot_persons}人` : '在线') : '离线'}
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className={cn('h-2 w-2 rounded-full', mgr ? 'bg-emerald-500' : 'bg-amber-400')} />
        {mgr ? '有店长' : '缺店长'}
      </span>
    </div>
  )
}

export function StoresPage() {
  const navigate = useNavigate()
  const { me, loading: meLoading } = useStore()
  const [items, setItems] = useState<StoreRow[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [createError, setCreateError] = useState('')
  const [q, setQ] = useState('')
  const [qDebounced, setQDebounced] = useState('')
  const [status, setStatus] = useState('')
  const [sort, setSort] = useState<SortState>({ key: 'id', order: 'desc' })
  const [page, setPage] = useState(1)

  useEffect(() => {
    const t = window.setTimeout(() => setQDebounced(q), 250)
    return () => window.clearTimeout(t)
  }, [q])
  const allowed = !!me?.can_manage_stores
  const tagMap = useTagMap(
    'store',
    items.map((x) => x.id),
  )

  async function load() {
    setLoading(true)
    setError('')
    try {
      const d = await api<{ items: StoreRow[] }>('/api/admin/stores')
      setItems(d.items || [])
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (meLoading || !allowed) return
    void load()
  }, [meLoading, allowed])

  const filtered = useMemo(() => {
    const needle = qDebounced.trim().toLowerCase()
    let rows = items.filter((s) => {
      if (status === 'on' && !s.enabled) return false
      if (status === 'off' && s.enabled) return false
      if (status === 'online' && !s.center_online) return false
      if (status === 'offline' && s.center_online) return false
      if (status === 'nomgr' && s.has_manager) return false
      if (!needle) return true
      return (
        s.name.toLowerCase().includes(needle) ||
        (s.address_short || '').toLowerCase().includes(needle) ||
        String(s.id).includes(needle)
      )
    })
    const dir = sort.order === 'asc' ? 1 : -1
    rows = [...rows].sort((a, b) => {
      if (sort.key === 'name') return a.name.localeCompare(b.name, 'zh') * dir
      if (sort.key === 'enabled') return (Number(a.enabled) - Number(b.enabled)) * dir
      if (sort.key === 'online') return (Number(!!a.center_online) - Number(!!b.center_online)) * dir
      if (sort.key === 'bookings_today') return ((a.bookings_today || 0) - (b.bookings_today || 0)) * dir
      if (sort.key === 'address_short') {
        return (a.address_short || '').localeCompare(b.address_short || '', 'zh') * dir
      }
      return (a.id - b.id) * dir
    })
    return rows
  }, [items, qDebounced, status, sort])

  const total = filtered.length
  const pageItems = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  useEffect(() => {
    setPage(1)
  }, [qDebounced, status, sort.key, sort.order])

  async function create(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setCreateError('')
    try {
      const created = await api<{ id: number }>('/api/admin/stores', {
        method: 'POST',
        body: JSON.stringify({ name: name.trim() }),
      })
      setOpen(false)
      setName('')
      navigate(`/stores/${created.id}`)
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : '创建失败')
    } finally {
      setBusy(false)
    }
  }

  if (meLoading) return <p className="text-[var(--muted)]">加载中…</p>
  if (!allowed) return <p className="text-[var(--muted)]">仅管理员可管理门店</p>

  return (
    <div className="space-y-4">
      <PageHeader
        title="门店"
        description="开通、上下架与现场概况。详细状况在门店详情；店长许可请到「店长」。"
        actions={
          <Button
            onClick={() => {
              setCreateError('')
              setOpen(true)
            }}
          >
            新建
          </Button>
        }
      />
      <Toolbar
        q={q}
        onQ={setQ}
        placeholder="名称 / 地址 / ID"
        onRefresh={() => void load()}
        refreshing={loading}
      >
        <Segmented
          value={status}
          onChange={setStatus}
          options={[
            { value: '', label: '全部' },
            { value: 'on', label: '上架' },
            { value: 'off', label: '下架' },
            { value: 'online', label: '在线' },
            { value: 'offline', label: '离线' },
            { value: 'nomgr', label: '缺店长' },
          ]}
        />
        <FilterSelect
          value={`${sort.key}:${sort.order}`}
          onChange={(e) => {
            const [key, order] = e.target.value.split(':')
            setSort({ key, order: order === 'asc' ? 'asc' : 'desc' })
          }}
          aria-label="排序"
        >
          <option value="id:desc">新建优先</option>
          <option value="name:asc">名称 A→Z</option>
          <option value="online:desc">在线优先</option>
          <option value="bookings_today:desc">今日预约</option>
          <option value="enabled:desc">上架优先</option>
        </FilterSelect>
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="名称" col="name" sort={sort} onSort={(k) => setSort(nextSort(sort, k))} />
            <th className="px-3 py-2 font-medium">短地址</th>
            <SortTh label="现场" col="online" sort={sort} onSort={(k) => setSort(nextSort(sort, k))} />
            <SortTh label="近7日" col="bookings_today" sort={sort} onSort={(k) => setSort(nextSort(sort, k))} />
            <SortTh label="上架" col="enabled" sort={sort} onSort={(k) => setSort(nextSort(sort, k))} />
            <th className="px-3 py-2 font-medium">标签</th>
            <th className="px-3 py-2 font-medium">操作</th>
          </>
        }
        footer={<Pager page={page} pageSize={PAGE_SIZE} total={total} onPage={setPage} />}
      >
        {pageItems.length === 0 ? (
          <TableEmpty colSpan={7} loading={loading} error={error} empty="还没有门店" />
        ) : (
          pageItems.map((s) => (
            <tr
              key={s.id}
              tabIndex={0}
              className="cursor-pointer border-b border-[var(--border)]/70 transition hover:bg-[var(--primary-soft)]/40"
              onClick={() => navigate(`/stores/${s.id}`)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  navigate(`/stores/${s.id}`)
                }
              }}
            >
              <td className="px-3 py-2.5">
                <div className="font-medium">{s.name}</div>
                <div className="text-[11px] text-[var(--muted)]">
                  {s.has_gate ? '大门' : '无大门'}
                  {s.has_inner ? ' · 里门' : ''}
                </div>
              </td>
              <td className="px-3 py-2.5 text-[var(--muted)]">{s.address_short || '—'}</td>
              <td className="px-3 py-2.5">
                <StatusDots s={s} />
              </td>
              <td className="px-3 py-2.5">
                <div className="flex items-end gap-2">
                  <SparkBars series={s.bookings_7d || []} />
                  <span className="text-xs text-[var(--muted)]">今 {s.bookings_today ?? 0}</span>
                </div>
              </td>
              <td className="px-3 py-2.5">
                <span
                  className={
                    s.enabled
                      ? 'rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-800'
                      : 'rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600'
                  }
                >
                  {s.enabled ? '上架' : '下架'}
                </span>
              </td>
              <td className="px-3 py-2.5" onClick={(e) => e.stopPropagation()}>
                <TagCell
                  subject="store"
                  id={s.id}
                  tags={tagMap.map[String(s.id)]}
                  onChange={(id, tags) => tagMap.setFor(id, tags)}
                />
              </td>
              <td className="px-3 py-2.5" onClick={(e) => e.stopPropagation()}>
                <Button variant="outline" asChild>
                  <Link to={`/stores/${s.id}`}>详情</Link>
                </Button>
              </td>
            </tr>
          ))
        )}
      </TableCard>

      <Modal open={open} onOpenChange={setOpen} title="新建门店">
        <form className="space-y-3" onSubmit={(e) => void create(e)}>
          <div>
            <FieldLabel htmlFor="new-store-name">名称</FieldLabel>
            <Input
              id="new-store-name"
              value={name}
              maxLength={64}
              required
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          {createError ? <p className="text-sm text-red-600">{createError}</p> : null}
          <Button type="submit" disabled={busy}>
            {busy ? '创建中…' : '创建'}
          </Button>
        </form>
      </Modal>
    </div>
  )
}
