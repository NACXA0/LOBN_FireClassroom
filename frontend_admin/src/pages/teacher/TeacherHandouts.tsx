import { useEffect, useState, type FormEvent } from 'react'
import { api } from '@/lib/api'
import { Button } from '@/components/ui'

type Handout = {
  id: number
  title: string
  updated_at: number
  retain_until: number | null
  published: boolean
}

export function TeacherHandoutsPage() {
  const [items, setItems] = useState<Handout[]>([])
  const [title, setTitle] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const reload = () =>
    api<{ items: Handout[] }>('/api/admin/handouts').then((r) => setItems(r.items || []))

  useEffect(() => {
    reload().catch((e) => setErr(e instanceof Error ? e.message : '加载失败'))
  }, [])

  async function create(e: FormEvent) {
    e.preventDefault()
    if (!title.trim()) return
    setBusy(true)
    try {
      await api('/api/admin/handouts', {
        method: 'POST',
        body: JSON.stringify({ title: title.trim() }),
      })
      setTitle('')
      await reload()
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : '创建失败')
    } finally {
      setBusy(false)
    }
  }

  async function setRetain(id: number, days: number | null) {
    const retain_until = days === null ? 0 : Math.floor(Date.now() / 1000) + days * 86400
    await api(`/api/admin/handouts/${id}/retain`, {
      method: 'PATCH',
      body: JSON.stringify({ retain_until }),
    })
    await reload()
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">课件</h1>
      {err && <p className="text-sm text-[var(--danger)]">{err}</p>}
      <form onSubmit={create} className="flex gap-2">
        <input
          className="flex-1 rounded-md border px-3 py-2"
          placeholder="新建课件标题"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <Button type="submit" disabled={busy}>
          新建
        </Button>
      </form>
      <ul className="divide-y rounded-xl border bg-[var(--card)]">
        {items.map((h) => (
          <li key={h.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
            <div>
              <div className="font-medium">{h.title}</div>
              <div className="text-sm text-[var(--muted)]">
                更新 {new Date(h.updated_at * 1000).toLocaleString()}
                {!h.retain_until ? (
                  <span className="ml-2 text-orange-600">长期有效</span>
                ) : (
                  <span className="ml-2 text-orange-600">
                    保留至 {new Date(h.retain_until * 1000).toLocaleDateString()}
                  </span>
                )}
              </div>
            </div>
            <div className="flex gap-1">
              <Button type="button" variant="outline" onClick={() => setRetain(h.id, 7)}>
                7天
              </Button>
              <Button type="button" variant="outline" onClick={() => setRetain(h.id, null)}>
                长期
              </Button>
            </div>
          </li>
        ))}
        {!items.length && <li className="px-4 py-8 text-center text-[var(--muted)]">暂无课件</li>}
      </ul>
    </div>
  )
}
