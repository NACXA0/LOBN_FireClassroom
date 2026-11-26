import { useEffect, useState } from 'react'
import { Button, Card, Input } from '@/components/ui'
import { api } from '@/lib/api'

type DateOverride = {
  id?: number
  day: string
  closed_all_day: boolean
  open_minute_start: number
  open_minute_end: number
  note: string
}

export function OverridesTab() {
  const [overrides, setOverrides] = useState<DateOverride[]>([])
  const [ovDay, setOvDay] = useState('')
  const [ovNote, setOvNote] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api<{ items: DateOverride[] }>('/api/admin/date-overrides')
      .then((d) => setOverrides(d.items || []))
      .catch((e) => setError(e instanceof Error ? e.message : '加载失败'))
  }, [])

  async function addOverride() {
    if (!ovDay || busy) return
    setBusy(true)
    setError('')
    try {
      const row = await api<DateOverride>('/api/admin/date-overrides', {
        method: 'POST',
        body: JSON.stringify({ day: ovDay, closed_all_day: true, note: ovNote }),
      })
      setOverrides((prev) => [...prev.filter((x) => x.day !== row.day), row].sort((a, b) => a.day.localeCompare(b.day)))
      setOvDay('')
      setOvNote('')
    } catch (e) {
      setError(e instanceof Error ? e.message : '添加失败')
    } finally {
      setBusy(false)
    }
  }

  async function removeOverride(day: string) {
    setError('')
    try {
      await api(`/api/admin/date-overrides/${day}`, { method: 'DELETE' })
      setOverrides((prev) => prev.filter((x) => x.day !== day))
    } catch (e) {
      setError(e instanceof Error ? e.message : '删除失败')
    }
  }

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Input type="date" value={ovDay} onChange={(e) => setOvDay(e.target.value)} />
        <Input placeholder="备注" value={ovNote} onChange={(e) => setOvNote(e.target.value)} />
        <Button type="button" disabled={busy || !ovDay} onClick={() => void addOverride()}>
          添加停约日
        </Button>
      </div>
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
      <ul className="space-y-2 text-sm">
        {overrides.length === 0 ? (
          <li className="text-[var(--muted)]">暂无停约日</li>
        ) : (
          overrides.map((o) => (
            <li key={o.day} className="flex items-center justify-between rounded-lg border border-[var(--border)] px-3 py-2">
              <span>
                {o.day}
                {o.closed_all_day ? ' · 全天停约' : ''}
                {o.note ? ` · ${o.note}` : ''}
              </span>
              <Button variant="outline" type="button" onClick={() => void removeOverride(o.day)}>
                删除
              </Button>
            </li>
          ))
        )}
      </ul>
    </Card>
  )
}
