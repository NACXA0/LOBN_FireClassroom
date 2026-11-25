import { useEffect, useState, type FormEvent } from 'react'
import { Button, FieldLabel, Input, Modal, PageHeader, Section, Toggle } from '@/components/ui'
import { api } from '@/lib/api'
import { fetchStaffMe } from '@/lib/staff'

type Product = {
  id: number
  kind: string
  title: string
  price_fen: number
  visit_count: number
  valid_days: number
  daily_visits: number
  course_ids: number[]
  store_ids: number[]
  stores_unavailable: number
  enabled: boolean
  sort_order: number
}

type Course = { id: number; title: string }
type Store = { id: number; name: string }

function kindLabel(k: string) {
  if (k === 'subscription') return '订阅'
  if (k === 'course_pack') return '课程套餐'
  return '次卡'
}

export function ProductsPage() {
  const [items, setItems] = useState<Product[]>([])
  const [courses, setCourses] = useState<Course[]>([])
  const [stores, setStores] = useState<Store[]>([])
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false)
  const [kind, setKind] = useState<'session_pack' | 'subscription' | 'course_pack'>('session_pack')
  const [title, setTitle] = useState('')
  const [price, setPrice] = useState('30')
  const [visits, setVisits] = useState('1')
  const [days, setDays] = useState('30')
  const [daily, setDaily] = useState('1')
  const [selectedCourses, setSelectedCourses] = useState<number[]>([])
  const [allCourses, setAllCourses] = useState(true)
  const [allStores, setAllStores] = useState(true)
  const [selectedStores, setSelectedStores] = useState<number[]>([])
  const [canEditPrice, setCanEditPrice] = useState(true)

  async function load() {
    try {
      const [data, c, s, me] = await Promise.all([
        api<{ items: Product[] }>('/api/admin/products'),
        api<{ items: Course[] }>('/api/admin/courses').catch(() => ({ items: [] as Course[] })),
        api<{ items: Store[] }>('/api/admin/stores').catch(() => ({ items: [] as Store[] })),
        fetchStaffMe().catch(() => null),
      ])
      setItems(data.items)
      setCourses(c.items || [])
      setStores(s.items || [])
      setCanEditPrice(me ? !!me.can_edit_price || !!me.legacy : true)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  async function create(e: FormEvent) {
    e.preventDefault()
    await api('/api/admin/products', {
      method: 'POST',
      body: JSON.stringify({
        kind,
        title,
        price_fen: Math.round(Number(price) * 100),
        visit_count: kind === 'session_pack' ? Number(visits) : 0,
        valid_days: kind === 'subscription' || kind === 'course_pack' ? Number(days) : 0,
        daily_visits: kind === 'subscription' ? Number(daily) : 0,
        course_ids: kind === 'course_pack' ? (allCourses ? [] : selectedCourses) : [],
        store_ids: allStores ? [] : selectedStores,
        enabled: true,
      }),
    })
    setOpen(false)
    setTitle('')
    setAllStores(true)
    await load()
  }

  async function toggle(p: Product) {
    await api(`/api/admin/products/${p.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled: !p.enabled }),
    })
    await load()
  }

  if (error) return <p className="text-red-600">{error}</p>

  return (
    <div className="space-y-4">
      <PageHeader
        title="商品"
        description="次卡 / 订阅 / 课程套餐。可用门店默认全店；勾选部分门店后学员端仅提示「x 个门店不可用」。"
        actions={
          canEditPrice ? <Button onClick={() => setOpen(true)}>新建</Button> : undefined
        }
      />
      <Section title="在售">
        {!canEditPrice ? (
          <p className="mb-2 text-xs text-[var(--muted)]">当前角色不可改价或新建商品（运维只读列表）。</p>
        ) : null}
        <ul className="space-y-2">
          {items.map((p) => (
            <li
              key={p.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] px-3 py-3 text-sm"
            >
              <div>
                <div className="font-medium">
                  {p.title} <span className="text-[var(--muted)]">· {kindLabel(p.kind)}</span>
                </div>
                <div className="text-[var(--muted)]">
                  ¥{(p.price_fen / 100).toFixed(2)}
                  {p.kind === 'session_pack'
                    ? ` · ${p.visit_count} 次`
                    : p.kind === 'course_pack'
                      ? ` · ${p.valid_days} 天 · ${!p.course_ids?.length ? '全部课程' : `课程 ${p.course_ids.join(',')}`}`
                      : ` · ${p.valid_days} 天 · 每日 ${p.daily_visits || '不限'} 次`}
                  {p.store_ids?.length
                    ? ` · ${p.stores_unavailable || 0} 个门店不可用`
                    : ''}
                </div>
              </div>
              {canEditPrice ? (
                <label className="flex items-center gap-2">
                  <span>{p.enabled ? '上架' : '下架'}</span>
                  <Toggle checked={p.enabled} onCheckedChange={() => void toggle(p)} />
                </label>
              ) : (
                <span className="text-xs text-[var(--muted)]">{p.enabled ? '上架' : '下架'}</span>
              )}
            </li>
          ))}
          {items.length === 0 ? <li className="text-[var(--muted)]">还没有商品</li> : null}
        </ul>
      </Section>

      <Modal open={open} onOpenChange={setOpen} title="新建商品">
        <form className="space-y-3" onSubmit={(e) => void create(e)}>
          <div>
            <FieldLabel>类型</FieldLabel>
            <select
              className="w-full rounded-md border border-[var(--border)] px-3 py-2 text-sm"
              value={kind}
              onChange={(e) => setKind(e.target.value as typeof kind)}
            >
              <option value="session_pack">次卡</option>
              <option value="subscription">订阅</option>
              <option value="course_pack">课程套餐</option>
            </select>
          </div>
          <div>
            <FieldLabel>名称</FieldLabel>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>价格（元）</FieldLabel>
            <Input type="number" min={0} step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} />
          </div>
          {kind === 'session_pack' ? (
            <div>
              <FieldLabel>次数</FieldLabel>
              <Input type="number" min={1} value={visits} onChange={(e) => setVisits(e.target.value)} />
            </div>
          ) : null}
          {kind === 'subscription' ? (
            <>
              <div>
                <FieldLabel>有效天数</FieldLabel>
                <Input type="number" min={1} value={days} onChange={(e) => setDays(e.target.value)} />
              </div>
              <div>
                <FieldLabel>每日次数（0=不限次）</FieldLabel>
                <Input type="number" min={0} value={daily} onChange={(e) => setDaily(e.target.value)} />
              </div>
            </>
          ) : null}
          {kind === 'course_pack' ? (
            <>
              <div>
                <FieldLabel>有效天数</FieldLabel>
                <Input type="number" min={1} value={days} onChange={(e) => setDays(e.target.value)} />
              </div>
              <label className="flex items-center gap-2 text-sm">
                <Toggle checked={allCourses} onCheckedChange={setAllCourses} />
                解锁全部课程
              </label>
              {!allCourses ? (
                <div className="max-h-40 space-y-1 overflow-y-auto rounded border p-2 text-sm">
                  {courses.map((c) => (
                    <label key={c.id} className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={selectedCourses.includes(c.id)}
                        onChange={(e) => {
                          setSelectedCourses((prev) =>
                            e.target.checked ? [...prev, c.id] : prev.filter((x) => x !== c.id),
                          )
                        }}
                      />
                      {c.title}
                    </label>
                  ))}
                </div>
              ) : null}
            </>
          ) : null}
          <label className="flex items-center gap-2 text-sm">
            <Toggle checked={allStores} onCheckedChange={setAllStores} />
            全部门店可用（默认）
          </label>
          {!allStores ? (
            <div className="max-h-40 space-y-1 overflow-y-auto rounded border p-2 text-sm">
              {stores.map((s) => (
                <label key={s.id} className="flex items-center gap-2">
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
          <Button type="submit">创建</Button>
        </form>
      </Modal>
    </div>
  )
}
