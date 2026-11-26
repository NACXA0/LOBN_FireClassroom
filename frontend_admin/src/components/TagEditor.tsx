import { Plus, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, FieldLabel, Input } from '@/components/ui'
import {
  TAG_COLORS,
  batchSubjectTags,
  createPersonalTag,
  deletePersonalTag,
  getSubjectTags,
  listPersonalTags,
  setSubjectTags,
  type PersonalTag,
  type TagSubject,
} from '@/lib/tags'
import { cn } from '@/lib/utils'

export function TagChip({ tag, onRemove }: { tag: PersonalTag; onRemove?: () => void }) {
  return (
    <span
      className="inline-flex max-w-full items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium text-white"
      style={{ backgroundColor: tag.color }}
      title={tag.label}
    >
      <span className="truncate">{tag.label}</span>
      {onRemove ? (
        <button type="button" className="rounded-full opacity-80 hover:opacity-100" onClick={onRemove} aria-label="移除">
          <X size={12} />
        </button>
      ) : null}
    </span>
  )
}

/** 详情 / drawer 完整标签编辑。 */
export function TagEditor({
  subject,
  id,
  compact,
  onChange,
}: {
  subject: TagSubject
  id: number
  compact?: boolean
  onChange?: (tags: PersonalTag[]) => void
}) {
  const [catalog, setCatalog] = useState<PersonalTag[]>([])
  const [linked, setLinked] = useState<PersonalTag[]>([])
  const [label, setLabel] = useState('')
  const [color, setColor] = useState(TAG_COLORS[0])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function reload() {
    const [all, cur] = await Promise.all([listPersonalTags(), getSubjectTags(subject, id)])
    setCatalog(all)
    setLinked(cur)
    onChange?.(cur)
  }

  useEffect(() => {
    let cancelled = false
    setError('')
    Promise.all([listPersonalTags(), getSubjectTags(subject, id)])
      .then(([all, cur]) => {
        if (cancelled) return
        setCatalog(all)
        setLinked(cur)
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : '加载失败')
      })
    return () => {
      cancelled = true
    }
  }, [subject, id])

  async function toggle(tag: PersonalTag) {
    setBusy(true)
    setError('')
    try {
      const ids = linked.some((t) => t.id === tag.id)
        ? linked.filter((t) => t.id !== tag.id).map((t) => t.id)
        : [...linked.map((t) => t.id), tag.id]
      const next = await setSubjectTags(subject, id, ids)
      setLinked(next)
      onChange?.(next)
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存失败')
    } finally {
      setBusy(false)
    }
  }

  async function create() {
    const text = label.trim()
    if (!text) return
    setBusy(true)
    setError('')
    try {
      const created = await createPersonalTag(text, color)
      setCatalog((prev) => [created, ...prev])
      const next = await setSubjectTags(subject, id, [...linked.map((t) => t.id), created.id])
      setLinked(next)
      onChange?.(next)
      setLabel('')
    } catch (e) {
      setError(e instanceof Error ? e.message : '创建失败')
    } finally {
      setBusy(false)
    }
  }

  async function removeCatalog(tagId: number) {
    if (!confirm('删除该标签？将从所有对象上移除。')) return
    setBusy(true)
    try {
      await deletePersonalTag(tagId)
      await reload()
    } catch (e) {
      setError(e instanceof Error ? e.message : '删除失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={cn(compact ? 'space-y-2' : 'space-y-3 rounded-lg border border-dashed border-[var(--border)] p-3')}>
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium">个人标签</h2>
        <span className="text-[11px] text-[var(--muted)]">仅自己可见</span>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {linked.map((t) => (
          <TagChip key={t.id} tag={t} onRemove={busy ? undefined : () => void toggle(t)} />
        ))}
        {!linked.length ? <span className="text-xs text-[var(--muted)]">未打标签</span> : null}
      </div>
      <div className="flex flex-wrap gap-1.5">
        {catalog.map((t) => {
          const on = linked.some((l) => l.id === t.id)
          return (
            <button
              key={t.id}
              type="button"
              disabled={busy}
              onClick={() => void toggle(t)}
              onContextMenu={(e) => {
                e.preventDefault()
                void removeCatalog(t.id)
              }}
              className={cn(
                'rounded-full border px-2 py-0.5 text-xs transition',
                on ? 'border-transparent text-white' : 'border-[var(--border)] bg-white text-[var(--text)]',
              )}
              style={on ? { backgroundColor: t.color } : undefined}
              title="左键挂载 / 右键删除标签定义"
            >
              {t.label}
            </button>
          )
        })}
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <div className="min-w-[8rem] flex-1">
          <FieldLabel>新建标签</FieldLabel>
          <Input
            value={label}
            maxLength={24}
            placeholder="文案"
            onChange={(e) => setLabel(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault()
                void create()
              }
            }}
          />
        </div>
        <div className="flex gap-1 pb-1">
          {TAG_COLORS.map((c) => (
            <button
              key={c}
              type="button"
              className={cn('h-6 w-6 rounded-full border-2', color === c ? 'border-[var(--text)]' : 'border-transparent')}
              style={{ backgroundColor: c }}
              onClick={() => setColor(c)}
              aria-label={c}
            />
          ))}
        </div>
        <Button type="button" variant="outline" disabled={busy || !label.trim()} onClick={() => void create()}>
          <Plus size={14} />
          添加
        </Button>
      </div>
      {error ? <p className="text-xs text-red-600">{error}</p> : null}
    </div>
  )
}

/** 表格单元格：展示 + 点击展开编辑。 */
export function TagCell({
  subject,
  id,
  tags,
  onChange,
}: {
  subject: TagSubject
  id: number
  tags?: PersonalTag[]
  onChange?: (id: number, tags: PersonalTag[]) => void
}) {
  const [open, setOpen] = useState(false)
  const list = tags || []

  return (
    <div className="relative" onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        className="flex max-w-[10rem] flex-wrap items-center gap-1 rounded-md px-1 py-0.5 text-left hover:bg-[var(--bg)]"
        onClick={() => setOpen((v) => !v)}
        title="编辑标签"
      >
        {list.length ? (
          list.slice(0, 3).map((t) => <TagChip key={t.id} tag={t} />)
        ) : (
          <span className="text-xs text-[var(--muted)]">+</span>
        )}
        {list.length > 3 ? <span className="text-[10px] text-[var(--muted)]">+{list.length - 3}</span> : null}
      </button>
      {open ? (
        <div className="absolute left-0 top-8 z-50 w-80 rounded-xl border border-[var(--border)] bg-white p-3 shadow-xl">
          <TagEditor
            subject={subject}
            id={id}
            compact
            onChange={(next) => onChange?.(id, next)}
          />
          <div className="mt-2 text-right">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              关闭
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  )
}

export function useTagMap(subject: TagSubject, ids: number[]) {
  const [map, setMap] = useState<Record<string, PersonalTag[]>>({})
  const key = ids.join(',')

  useEffect(() => {
    let cancelled = false
    if (!ids.length) {
      setMap({})
      return
    }
    batchSubjectTags(subject, ids)
      .then((m) => {
        if (!cancelled) setMap(m)
      })
      .catch(() => {
        if (!cancelled) setMap({})
      })
    return () => {
      cancelled = true
    }
  }, [subject, key])

  function setFor(id: number, tags: PersonalTag[]) {
    setMap((prev) => ({ ...prev, [String(id)]: tags }))
  }

  return { map, setFor }
}
