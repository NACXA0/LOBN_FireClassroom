import { StickyNote } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Textarea } from '@/components/ui'
import { api } from '@/lib/api'
import { cn } from '@/lib/utils'

const MAX = 2000

type Subject = 'user' | 'teacher' | 'staff'

/** 表格备注格：点击直接编辑，失焦保存。 */
export function NoteCell({
  subject,
  id,
  flagged,
  onFlagChange,
}: {
  subject: Subject
  id: number
  flagged?: boolean
  onFlagChange?: (id: number, hasNote: boolean) => void
}) {
  const [open, setOpen] = useState(false)
  const [body, setBody] = useState('')
  const [saved, setSaved] = useState('')
  const [ready, setReady] = useState(false)
  const [status, setStatus] = useState('')
  const [hasNote, setHasNote] = useState(!!flagged)
  const rootRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    setHasNote(!!flagged)
  }, [flagged])

  useEffect(() => {
    if (!open) return
    let cancelled = false
    setReady(false)
    setStatus('')
    api<{ body: string }>(`/api/admin/private-notes/${subject}/${id}`)
      .then((data) => {
        if (cancelled) return
        const text = data.body || ''
        setBody(text)
        setSaved(text)
        setReady(true)
      })
      .catch((e) => {
        if (!cancelled) setStatus(e instanceof Error ? e.message : '读取失败')
      })
    return () => {
      cancelled = true
    }
  }, [open, subject, id])

  async function save() {
    if (!ready || body === saved) return
    const next = body.slice(0, MAX)
    try {
      const data = await api<{ body: string }>(`/api/admin/private-notes/${subject}/${id}`, {
        method: 'PUT',
        body: JSON.stringify({ body: next }),
      })
      setBody(data.body)
      setSaved(data.body)
      const nextFlag = !!(data.body || '').trim()
      setHasNote(nextFlag)
      onFlagChange?.(id, nextFlag)
      setStatus('已保存')
    } catch (e) {
      setStatus(e instanceof Error ? e.message : '保存失败')
    }
  }

  useEffect(() => {
    if (!open) return
    function onDoc(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [open])

  return (
    <div ref={rootRef} className="relative inline-block" onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        className={cn(
          'inline-flex h-8 w-8 items-center justify-center rounded-md outline-none hover:bg-[var(--bg)]',
          hasNote ? 'text-[var(--accent)]' : 'text-[var(--muted)]',
        )}
        title={hasNote ? '编辑备注' : '添加备注'}
        aria-label={hasNote ? '编辑备注' : '添加备注'}
        onClick={() => {
          if (open) void save().finally(() => setOpen(false))
          else setOpen(true)
        }}
      >
        <StickyNote size={14} />
      </button>
      {open ? (
        <div className="absolute left-0 top-9 z-50 w-72 rounded-xl border border-[var(--border)] bg-white p-3 shadow-xl">
          <div className="mb-2 flex items-baseline justify-between gap-2">
            <span className="text-sm font-medium">私人备注</span>
            <span className="text-[11px] text-[var(--muted)]">仅自己可见</span>
          </div>
          <Textarea
            rows={5}
            maxLength={MAX}
            autoFocus
            value={body}
            disabled={!ready && !status}
            placeholder="写给自己的备注"
            onChange={(e) => {
              setBody(e.target.value)
              setStatus('')
            }}
            onBlur={() => void save()}
          />
          <div className="mt-1 flex justify-between text-[11px] text-[var(--muted)]">
            <span>{status}</span>
            <span>
              {body.length}/{MAX}
            </span>
          </div>
        </div>
      ) : null}
    </div>
  )
}
