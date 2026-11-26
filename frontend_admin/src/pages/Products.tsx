import { useEffect, useState, type FormEvent } from 'react'
import { TableCard } from '@/components/DataTable'
import { TagCell, useTagMap } from '@/components/TagEditor'
import { Button, FieldLabel, Input, Modal, PageHeader, Segmented, Toggle } from '@/components/ui'
import { api } from '@/lib/api'
import { invalidatePrefix } from '@/lib/query'
import { useStore } from '@/lib/storeContext'
import { cn } from '@/lib/utils'

type Product = {
  id: number
  kind: string
  title: string
  price_fen: number
  visit_count: number
  valid_days: number
  daily_visits: number
  store_ids: number[]
  stores_unavailable: number
  enabled: boolean
  is_demo?: boolean
  sort_order: number
}

type Store = { id: number; name: string }

type Segment = 'session_pack' | 'subscription'
type ArchiveFilter = 'all' | 'true' | 'false'

const selectCls = 'w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm'

const PERIODS: { value: string; label: string }[] = [
  { value: '7', label: '7天' },
  { value: '30', label: '1个月' },
  { value: '180', label: '6个月' },
  { value: '365', label: '1年' },
  { value: 'custom', label: '自定义' },
]

function idsOf(raw: unknown): number[] {
  if (Array.isArray(raw)) return raw.map((id) => Number(id)).filter((id) => Number.isFinite(id))
  if (typeof raw === 'string' && raw.trim()) {
    try {
      return idsOf(JSON.parse(raw))
    } catch {
      return []
    }
  }
  return []
}

function periodLabel(days: number) {
  if (days === 7) return '7天'
  if (days === 30) return '1个月'
  if (days === 180) return '6个月'
  if (days === 365) return '1年'
  if (days > 0) return `自定义 · ${days}天`
  return '自定义'
}

function periodFromDays(days: number) {
  if (days === 7 || days === 30 || days === 180 || days === 365) return String(days)
  return 'custom'
}

function specOf(p: Product) {
  if (p.kind === 'session_pack') return `可来 ${p.visit_count} 天 · ${p.valid_days} 天内有效`
  return periodLabel(p.valid_days)
}

export function ProductsPage() {
  const { activeStoreId, me } = useStore()
  const [items, setItems] = useState<Product[]>([])
  const [stores, setStores] = useState<Store[]>([])
  const [error, setError] = useState('')
  const [segment, setSegment] = useState<Segment>('session_pack')
  const [archive, setArchive] = useState<ArchiveFilter>('true')
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<Product | null>(null)
  const [title, setTitle] = useState('')
  const [price, setPrice] = useState('30')
  const [visits, setVisits] = useState('1')
  const [validDays, setValidDays] = useState('30')
  const [period, setPeriod] = useState('30')
  const [customDays, setCustomDays] = useState('45')
  const [allStores, setAllStores] = useState(true)
  const [selectedStores, setSelectedStores] = useState<number[]>([])
  const [formError, setFormError] = useState('')

  const canEditPrice = me ? !!(me.can_edit_price || me.legacy) : false
  const isEdit = !!editing

  async function load() {
    try {
      const [data, storeRes] = await Promise.all([
        api<{ items: Product[] }>('/api/admin/products'),
        api<{ items: Store[] }>('/api/admin/stores').catch(() => ({ items: [] as Store[] })),
      ])
      setItems(data.items || [])
      setStores(storeRes.items || [])
      setError('')
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  function storeNames(ids: number[]) {
    if (!ids.length) return '全部门店'
    return ids.map((id) => stores.find((s) => s.id === id)?.name || `#${id}`).join('、')
  }

  const tagMap = useTagMap('product', items.map((x) => x.id))
  const visible = items.filter((p) => {
    if (p.kind !== segment) return false
    if (archive === 'true' && !p.enabled) return false
    if (archive === 'false' && p.enabled) return false
    const ids = idsOf(p.store_ids)
    if (activeStoreId == null) return true
    return ids.length === 0 || ids.includes(activeStoreId)
  })

  function fillForm(p?: Product) {
    if (p) {
      setTitle(p.title)
      setPrice(String(p.price_fen / 100))
      setVisits(String(p.visit_count || 1))
      setValidDays(String(p.valid_days || 30))
      const per = periodFromDays(p.valid_days)
      setPeriod(per)
      setCustomDays(per === 'custom' ? String(p.valid_days || 45) : '45')
      const ids = idsOf(p.store_ids)
      setAllStores(ids.length === 0)
      setSelectedStores(ids.length ? ids : activeStoreId != null ? [activeStoreId] : [])
    } else {
      setTitle('')
      setPrice('30')
      setVisits('1')
      setValidDays('30')
      setPeriod('30')
      setCustomDays('45')
      setAllStores(true)
      setSelectedStores(activeStoreId != null ? [activeStoreId] : [])
    }
    setFormError('')
  }

  function openCreate() {
    setEditing(null)
    fillForm()
    setOpen(true)
  }

  function openEdit(p: Product) {
    setEditing(p)
    fillForm(p)
    setOpen(true)
  }

  const formKind: Segment = (editing?.kind as Segment) || segment

  function resolveDays() {
    if (formKind === 'session_pack') return Number(validDays)
    return period === 'custom' ? Number(customDays) : Number(period)
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!allStores && selectedStores.length === 0) {
      setFormError('请选择适用门店')
      return
    }
    const days = resolveDays()
    if (!Number.isFinite(days) || days < 0) {
      setFormError('请填写有效天数')
      return
    }
    setFormError('')
    const payload = {
      title,
      price_fen: Math.round(Number(price) * 100),
      visit_count: formKind === 'session_pack' ? Number(visits) : 0,
      valid_days: days,
      daily_visits: 0,
      course_ids: [] as number[],
      store_ids: allStores ? [] : selectedStores,
    }
    try {
      if (editing) {
        await api(`/api/admin/products/${editing.id}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        })
      } else {
        await api('/api/admin/products', {
          method: 'POST',
          body: JSON.stringify({
            kind: segment,
            ...payload,
            enabled: true,
          }),
        })
      }
      invalidatePrefix('/api/admin/products')
      setOpen(false)
      setEditing(null)
      await load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : isEdit ? '保存失败' : '创建失败')
    }
  }

  async function toggle(p: Product) {
    await api(`/api/admin/products/${p.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled: !p.enabled }),
    })
    invalidatePrefix('/api/admin/products')
    await load()
  }

  if (error) return <p className="text-red-600">{error}</p>

  return (
    <div className="space-y-4">
      <PageHeader
        title="商品"
        actions={canEditPrice ? <Button onClick={openCreate}>新建</Button> : undefined}
      />
      <div className="flex flex-wrap items-center gap-3">
        <Segmented
          value={segment}
          onChange={setSegment}
          options={[
            { value: 'session_pack', label: '天卡' },
            { value: 'subscription', label: '订阅' },
          ]}
        />
        <select
          className="rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={archive}
          onChange={(e) => setArchive(e.target.value as ArchiveFilter)}
        >
          <option value="all">全部</option>
          <option value="true">上架</option>
          <option value="false">已下架</option>
        </select>
      </div>
      {!canEditPrice && me ? <p className="text-xs text-[var(--muted)]">当前角色不可改价或新建商品。</p> : null}
      <TableCard
        headers={
          <>
            <th className="px-2 py-2 font-medium">名称</th>
            <th className="px-2 py-2 font-medium">价格</th>
            <th className="px-2 py-2 font-medium">规格</th>
            <th className="px-2 py-2 font-medium">适用门店</th>
            <th className="px-2 py-2 font-medium">上架</th>
            <th className="px-2 py-2 font-medium">标签</th>
            <th className="px-2 py-2 font-medium">操作</th>
          </>
        }
      >
        {visible.map((p) => (
          <tr key={p.id} className="border-b border-slate-100">
            <td className="px-2 py-2 font-medium">
              <span className="inline-flex items-center gap-1.5">
                {p.title}
                {p.is_demo ? (
                  <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-normal text-amber-800">
                    示例
                  </span>
                ) : null}
              </span>
            </td>
            <td className="px-2 py-2">¥{(p.price_fen / 100).toFixed(2)}</td>
            <td className="px-2 py-2">{specOf(p)}</td>
            <td className="max-w-xs px-2 py-2">{storeNames(idsOf(p.store_ids))}</td>
            <td className="px-2 py-2">
              {canEditPrice ? (
                <Toggle checked={p.enabled} onCheckedChange={() => void toggle(p)} />
              ) : (
                <span className="text-xs text-[var(--muted)]">{p.enabled ? '上架' : '下架'}</span>
              )}
            </td>
            <td className="px-2 py-2">
              <TagCell subject="product" id={p.id} tags={tagMap.map[String(p.id)]} onChange={(id, tags) => tagMap.setFor(id, tags)} />
            </td>
            <td className="px-2 py-2">
              {canEditPrice ? (
                <Button variant="outline" className="px-2 py-1 text-xs" onClick={() => openEdit(p)}>
                  编辑
                </Button>
              ) : (
                <span className="text-xs text-[var(--muted)]">—</span>
              )}
            </td>
          </tr>
        ))}
        {visible.length === 0 ? (
          <tr>
            <td className="px-2 py-4 text-[var(--muted)]" colSpan={7}>
              {segment === 'session_pack' ? '暂无天卡' : '暂无订阅'}
            </td>
          </tr>
        ) : null}
      </TableCard>

      <Modal
        open={open}
        onOpenChange={(v) => {
          setOpen(v)
          if (!v) setEditing(null)
        }}
        title={
          isEdit
            ? `编辑${editing?.kind === 'subscription' ? '订阅' : '天卡'}`
            : segment === 'session_pack'
              ? '新建天卡'
              : '新建订阅'
        }
      >
        <form className="space-y-3" onSubmit={(e) => void submit(e)}>
          <div>
            <FieldLabel>名称</FieldLabel>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>价格（元）</FieldLabel>
            <Input type="number" min={0} step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} />
          </div>
          {formKind === 'session_pack' ? (
            <>
              <div>
                <FieldLabel>可来天数</FieldLabel>
                <Input type="number" min={1} value={visits} onChange={(e) => setVisits(e.target.value)} />
              </div>
              <div>
                <FieldLabel>有效天数</FieldLabel>
                <Input type="number" min={0} value={validDays} onChange={(e) => setValidDays(e.target.value)} />
              </div>
            </>
          ) : (
            <>
              <div>
                <FieldLabel>规格</FieldLabel>
                <select className={selectCls} value={period} onChange={(e) => setPeriod(e.target.value)}>
                  {PERIODS.map((item) => (
                    <option key={item.value} value={item.value}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </div>
              {period === 'custom' ? (
                <div>
                  <FieldLabel>自定义天数</FieldLabel>
                  <Input type="number" min={1} value={customDays} onChange={(e) => setCustomDays(e.target.value)} />
                </div>
              ) : null}
            </>
          )}
          <label className="flex items-center gap-2 text-sm">
            <Toggle checked={allStores} onCheckedChange={setAllStores} />
            全部门店可用
          </label>
          {!allStores ? (
            <div className="max-h-40 space-y-1 overflow-y-auto rounded-lg border border-[var(--border)] p-2 text-sm">
              {stores.map((s) => (
                <label key={s.id} className={cn('flex items-center gap-2')}>
                  <input
                    type="checkbox"
                    checked={selectedStores.includes(s.id)}
                    onChange={(e) => {
                      setSelectedStores((prev) =>
                        e.target.checked ? [...prev, s.id] : prev.filter((x) => x !== s.id),
                      )
                    }}
                  />
                  {s.name}
                </label>
              ))}
              {stores.length === 0 ? <div className="text-[var(--muted)]">请先建门店</div> : null}
            </div>
          ) : null}
          {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
          <Button type="submit">{isEdit ? '保存' : '创建'}</Button>
        </form>
      </Modal>
    </div>
  )
}
