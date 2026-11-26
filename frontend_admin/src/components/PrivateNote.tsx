import { useEffect, useState } from 'react'
import { Textarea } from '@/components/ui'
import { api } from '@/lib/api'
import { cn } from '@/lib/utils'

const MAX = 2000

/** 私人备注：用于 drawer / 详情页次要区块，不占独立侧栏。 */
export function PrivateNote({
  subject,
  id,
  compact,
  className,
  onSaved,
}: {
  subject: 'user' | 'teacher' | 'staff'
  id: number
  compact?: boolean
  className?: string
  onSaved?: (hasNote: boolean) => void
}) {
  const [body, setBody] = useState('')
  const [saved, setSaved] = useState('')
  const [ready, setReady] = useState(false)
  const [status, setStatus] = useState('')

  useEffect(() => {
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
  }, [subject, id])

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
      setStatus('已保存')
      onSaved?.(!!(data.body || '').trim())
    } catch (e) {
      setStatus(e instanceof Error ? e.message : '保存失败')
    }
  }

  return (
    <div className={cn(compact ? 'space-y-1.5' : 'space-y-2 rounded-lg border border-dashed border-[var(--border)] p-3', className)}>
      <div className="flex items-baseline justify-between gap-2">
        <h2 className={cn('font-medium', compact ? 'text-sm' : 'text-sm')}>私人备注</h2>
        <span className="text-[11px] text-[var(--muted)]">仅自己可见 · 失焦保存</span>
      </div>
      <Textarea
        rows={compact ? 4 : 5}
        maxLength={MAX}
        value={body}
        disabled={!ready && !status}
        placeholder="写给自己的备注"
        onChange={(e) => {
          setBody(e.target.value)
          setStatus('')
        }}
        onBlur={() => void save()}
      />
      <div className="flex justify-between text-[11px] text-[var(--muted)]">
        <span>{status}</span>
        <span>
          {body.length}/{MAX}
        </span>
      </div>
    </div>
  )
}
