import {
  DndContext,
  type DragEndEvent,
  PointerSensor,
  useDraggable,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import { CSS } from '@dnd-kit/utilities'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '@/lib/api'
import { Button } from '@/components/ui'
import { cn } from '@/lib/utils'

type Block = {
  id: number
  kind: 'shift' | 'session'
  start_ts: number
  end_ts: number
  title?: string
  status?: string
  room_id?: number
}

const HOUR_W = 64
const DAY_H = 56
const DAYS = 7

function startOfDay(ts: number) {
  const d = new Date(ts * 1000)
  d.setHours(0, 0, 0, 0)
  return d.getTime() / 1000
}

function overlaps(a: Block, b: Block) {
  if (a.id === b.id && a.kind === b.kind) return false
  return a.start_ts < b.end_ts && a.end_ts > b.start_ts
}

function BlockBar({
  block,
  dayStart,
  conflict,
  onDelete,
}: {
  block: Block
  dayStart: number
  conflict: boolean
  onDelete: () => void
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: `${block.kind}-${block.id}`,
    data: block,
  })
  const left = ((block.start_ts - dayStart) / 3600) * HOUR_W
  const width = Math.max(40, ((block.end_ts - block.start_ts) / 3600) * HOUR_W)
  const style = {
    left,
    width,
    transform: CSS.Translate.toString(transform),
  }
  return (
    <div
      ref={setNodeRef}
      style={style}
      className={cn(
        'absolute top-1.5 flex h-10 cursor-grab items-center gap-1 overflow-hidden rounded-md px-2 text-xs text-white active:cursor-grabbing',
        block.kind === 'shift' ? 'bg-sky-600' : 'bg-[var(--primary)]',
        conflict && 'ring-2 ring-red-500 ring-offset-1',
        isDragging && 'opacity-80 shadow-lg',
      )}
      {...listeners}
      {...attributes}
      title={block.kind === 'shift' ? '值班' : block.title || '约课'}
    >
      <span className="truncate">{block.kind === 'shift' ? '值班' : block.title || '约课'}</span>
      <button
        type="button"
        className="ml-auto shrink-0 rounded bg-black/20 px-1"
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => {
          e.stopPropagation()
          onDelete()
        }}
      >
        ×
      </button>
    </div>
  )
}

export function TeacherSchedulePage() {
  const [blocks, setBlocks] = useState<Block[]>([])
  const [anchor, setAnchor] = useState(() => startOfDay(Date.now() / 1000))
  const [conflicts, setConflicts] = useState<Set<string>>(new Set())
  const [err, setErr] = useState('')
  const conflictTimer = useRef<number | null>(null)

  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }))

  const reload = useCallback(async () => {
    const from_ts = anchor
    const to_ts = anchor + DAYS * 86400
    const data = await api<{ shifts: Block[]; sessions: Block[] }>(
      `/api/admin/teacher/schedule?from_ts=${from_ts}&to_ts=${to_ts}`,
    )
    const next: Block[] = [
      ...(data.shifts || []).map((s) => ({ ...s, kind: 'shift' as const })),
      ...(data.sessions || []).map((s) => ({
        ...s,
        kind: 'session' as const,
        title: (s as Block & { title?: string }).title,
      })),
    ]
    setBlocks(next)
    setConflicts(new Set())
  }, [anchor])

  useEffect(() => {
    reload().catch((e) => setErr(e instanceof Error ? e.message : '加载失败'))
  }, [reload])

  const days = useMemo(
    () => Array.from({ length: DAYS }, (_, i) => anchor + i * 86400),
    [anchor],
  )

  function markConflicts(list: Block[]) {
    const bad = new Set<string>()
    for (let i = 0; i < list.length; i++) {
      for (let j = i + 1; j < list.length; j++) {
        if (overlaps(list[i], list[j])) {
          bad.add(`${list[i].kind}-${list[i].id}`)
          bad.add(`${list[j].kind}-${list[j].id}`)
        }
      }
    }
    setConflicts(bad)
    return bad
  }

  async function onDragEnd(ev: DragEndEvent) {
    const block = ev.active.data.current as Block | undefined
    if (!block || !ev.delta) return
    const hours = ev.delta.x / HOUR_W
    const deltaSec = Math.round(hours * 2) * 1800 // 半小时步进
    if (!deltaSec) return
    const next = blocks.map((b) =>
      b.id === block.id && b.kind === block.kind
        ? { ...b, start_ts: b.start_ts + deltaSec, end_ts: b.end_ts + deltaSec }
        : b,
    )
    setBlocks(next)
    if (conflictTimer.current) window.clearTimeout(conflictTimer.current)
    conflictTimer.current = window.setTimeout(async () => {
      const bad = markConflicts(next)
      const key = `${block.kind}-${block.id}`
      if (bad.has(key)) {
        setErr('冲突：时段与其他值班/约课重叠')
        return
      }
      setErr('')
      try {
        const moved = next.find((b) => b.id === block.id && b.kind === block.kind)!
        const path =
          block.kind === 'shift'
            ? `/api/admin/teacher/schedule/shifts/${block.id}`
            : `/api/admin/teacher/schedule/sessions/${block.id}`
        await api(path, {
          method: 'PATCH',
          body: JSON.stringify({ start_ts: moved.start_ts, end_ts: moved.end_ts }),
        })
      } catch (e) {
        setErr(e instanceof Error ? e.message : '保存失败')
        await reload()
      }
    }, 400)
  }

  async function onDelete(block: Block) {
    if (!window.confirm(block.kind === 'shift' ? '删除这段值班？' : '取消这节课？')) return
    try {
      if (block.kind === 'shift') {
        await api(`/api/admin/teacher/schedule/shifts/${block.id}`, { method: 'DELETE' })
      } else {
        await api(`/api/admin/course-sessions/${block.id}/cancel`, {
          method: 'POST',
          body: '{}',
        })
      }
      await reload()
    } catch (e) {
      setErr(e instanceof Error ? e.message : '删除失败')
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">我的时间</h1>
        <div className="flex gap-2">
          <Button type="button" variant="outline" onClick={() => setAnchor((a) => a - 7 * 86400)}>
            上一周
          </Button>
          <Button type="button" variant="outline" onClick={() => setAnchor(startOfDay(Date.now() / 1000))}>
            本周
          </Button>
          <Button type="button" variant="outline" onClick={() => setAnchor((a) => a + 7 * 86400)}>
            下一周
          </Button>
        </div>
      </div>
      <p className="text-sm text-[var(--muted)]">拖动调整；松手后 400ms 内标出冲突。删除需确认。</p>
      {err && <p className="text-sm text-[var(--danger)]">{err}</p>}
      <DndContext sensors={sensors} onDragEnd={onDragEnd}>
        <div className="overflow-x-auto rounded-xl border bg-[var(--card)]">
          <div className="min-w-[1600px]">
            <div className="flex border-b text-xs text-[var(--muted)]">
              <div className="w-24 shrink-0 px-2 py-2">日期</div>
              <div className="relative flex-1">
                <div className="flex">
                  {Array.from({ length: 24 }, (_, h) => (
                    <div key={h} style={{ width: HOUR_W }} className="border-l px-1 py-2">
                      {String(h).padStart(2, '0')}
                    </div>
                  ))}
                </div>
              </div>
            </div>
            {days.map((dayStart) => {
              const dayBlocks = blocks.filter(
                (b) => b.end_ts > dayStart && b.start_ts < dayStart + 86400,
              )
              return (
                <div key={dayStart} className="flex border-b" style={{ height: DAY_H }}>
                  <div className="flex w-24 shrink-0 items-center px-2 text-sm">
                    {new Date(dayStart * 1000).toLocaleDateString(undefined, {
                      weekday: 'short',
                      month: 'numeric',
                      day: 'numeric',
                    })}
                  </div>
                  <div className="relative flex-1">
                    {Array.from({ length: 24 }, (_, h) => (
                      <div
                        key={h}
                        className="absolute top-0 h-full border-l border-[var(--border)]/40"
                        style={{ left: h * HOUR_W }}
                      />
                    ))}
                    {dayBlocks.map((b) => (
                      <BlockBar
                        key={`${b.kind}-${b.id}`}
                        block={b}
                        dayStart={dayStart}
                        conflict={conflicts.has(`${b.kind}-${b.id}`)}
                        onDelete={() => onDelete(b)}
                      />
                    ))}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </DndContext>
    </div>
  )
}
