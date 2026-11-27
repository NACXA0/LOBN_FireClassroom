import { useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '@/lib/api'
import { courseSessionStatusLabel } from '@/lib/labels'
import { Button } from '@/components/ui'

type Session = {
  id: number
  title: string
  store_id: number
  start_ts: number
  end_ts: number
  mode: string
  status: string
  enroll_count: number
  capacity: number
  free_visit: boolean
}

type Me = { bound_store_ids: number[]; favorite_store_ids: number[]; status: string }

export function TeacherCoursesPage() {
  const [params] = useSearchParams()
  const [items, setItems] = useState<Session[]>([])
  const [me, setMe] = useState<Me | null>(null)
  const [showNew, setShowNew] = useState(params.get('new') === '1')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [form, setForm] = useState({
    store_id: 0,
    start: '',
    end: '',
    mode: 'scheduled',
    capacity: 12,
    min_enroll: 3,
    quorum_deadline: '',
    title: '',
  })

  const reload = async () => {
    const [m, s] = await Promise.all([
      api<Me>('/api/admin/teacher/me'),
      api<{ items: Session[] }>('/api/admin/course-sessions?mine=1'),
    ])
    setMe(m)
    setItems(s.items || [])
    const stores = [...(m.favorite_store_ids || []), ...(m.bound_store_ids || [])]
    const first = stores[0]
    if (first && !form.store_id) setForm((f) => ({ ...f, store_id: first }))
  }

  useEffect(() => {
    reload().catch((e) => setErr(e instanceof Error ? e.message : '加载失败'))
  }, [])

  async function onCreate(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      const start_ts = new Date(form.start).getTime() / 1000
      const end_ts = new Date(form.end).getTime() / 1000
      const quorum_deadline_ts =
        form.mode === 'quorum' && form.quorum_deadline
          ? new Date(form.quorum_deadline).getTime() / 1000
          : 0
      await api('/api/admin/course-sessions', {
        method: 'POST',
        body: JSON.stringify({
          store_id: form.store_id,
          start_ts,
          end_ts,
          mode: form.mode,
          capacity: form.capacity,
          min_enroll: form.min_enroll,
          quorum_deadline_ts,
          title: form.title,
        }),
      })
      setShowNew(false)
      await reload()
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : '提交失败')
    } finally {
      setBusy(false)
    }
  }

  async function cancel(id: number) {
    if (!window.confirm('取消这节课？')) return
    await api(`/api/admin/course-sessions/${id}/cancel`, { method: 'POST', body: '{}' })
    await reload()
  }

  const stores = me
    ? [...new Set([...(me.favorite_store_ids || []), ...(me.bound_store_ids || [])])]
    : []

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">约课</h1>
        <Button type="button" onClick={() => setShowNew(true)}>
          申请约课
        </Button>
      </div>
      {err && <p className="text-sm text-[var(--danger)]">{err}</p>}
      {showNew && (
        <form onSubmit={onCreate} className="space-y-3 rounded-xl border bg-[var(--card)] p-4">
          <label className="block text-sm">
            门店
            <select
              className="mt-1 w-full rounded-md border px-3 py-2"
              value={form.store_id}
              onChange={(e) => setForm({ ...form, store_id: Number(e.target.value) })}
              required
            >
              <option value={0} disabled>
                选择门店
              </option>
              {stores.map((id) => (
                <option key={id} value={id}>
                  门店 #{id}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            标题
            <input
              className="mt-1 w-full rounded-md border px-3 py-2"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm">
              开始
              <input
                type="datetime-local"
                className="mt-1 w-full rounded-md border px-3 py-2"
                value={form.start}
                onChange={(e) => setForm({ ...form, start: e.target.value })}
                required
              />
            </label>
            <label className="block text-sm">
              结束
              <input
                type="datetime-local"
                className="mt-1 w-full rounded-md border px-3 py-2"
                value={form.end}
                onChange={(e) => setForm({ ...form, end: e.target.value })}
                required
              />
            </label>
          </div>
          <div className="flex gap-2">
            {(['scheduled', 'quorum'] as const).map((m) => (
              <button
                key={m}
                type="button"
                className={`rounded-full px-3 py-1 text-sm ${
                  form.mode === m ? 'bg-[var(--primary)] text-white' : 'bg-[var(--muted)]/20'
                }`}
                onClick={() => setForm({ ...form, mode: m })}
              >
                {m === 'scheduled' ? '定时' : '约满'}
              </button>
            ))}
          </div>
          <label className="block text-sm">
            人数上限
            <input
              type="number"
              min={1}
              className="mt-1 w-full rounded-md border px-3 py-2"
              value={form.capacity}
              onChange={(e) => setForm({ ...form, capacity: Number(e.target.value) })}
            />
          </label>
          {form.mode === 'quorum' && (
            <>
              <label className="block text-sm">
                最少人数
                <input
                  type="number"
                  min={1}
                  className="mt-1 w-full rounded-md border px-3 py-2"
                  value={form.min_enroll}
                  onChange={(e) => setForm({ ...form, min_enroll: Number(e.target.value) })}
                />
              </label>
              <label className="block text-sm">
                成团截止
                <input
                  type="datetime-local"
                  className="mt-1 w-full rounded-md border px-3 py-2"
                  value={form.quorum_deadline}
                  onChange={(e) => setForm({ ...form, quorum_deadline: e.target.value })}
                  required
                />
              </label>
            </>
          )}
          <div className="flex gap-2">
            <Button type="submit" disabled={busy}>
              {busy ? '提交中' : '提交'}
            </Button>
            <Button type="button" variant="outline" onClick={() => setShowNew(false)}>
              取消
            </Button>
          </div>
        </form>
      )}
      <ul className="divide-y rounded-xl border bg-[var(--card)]">
        {items.map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-3 px-4 py-3">
            <div className="min-w-0">
              <div className="font-medium">{s.title || `约课 #${s.id}`}</div>
              <div className="text-sm text-[var(--muted)]">
                {new Date(s.start_ts * 1000).toLocaleString()} · {courseSessionStatusLabel(s.status)} ·{' '}
                {s.enroll_count}/{s.capacity}
                {s.free_visit ? ' · 免次' : ''}
              </div>
            </div>
            {(s.status === 'pending' || s.status === 'open') && (
              <Button type="button" variant="outline" onClick={() => cancel(s.id)}>
                {s.status === 'pending' ? '撤回' : '取消这节课'}
              </Button>
            )}
          </li>
        ))}
        {!items.length && <li className="px-4 py-8 text-center text-[var(--muted)]">暂无约课</li>}
      </ul>
    </div>
  )
}
