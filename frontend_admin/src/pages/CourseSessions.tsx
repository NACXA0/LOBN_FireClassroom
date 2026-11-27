import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { courseSessionStatusLabel } from '@/lib/labels'
import { Button } from '@/components/ui'
import { useStore } from '@/lib/storeContext'

type Session = {
  id: number
  title: string
  teacher_name: string
  start_ts: number
  end_ts: number
  mode: string
  status: string
  enroll_count: number
  capacity: number
  free_visit: boolean
}

export function CourseSessionsPage() {
  const { activeStoreId } = useStore()
  const [items, setItems] = useState<Session[]>([])
  const [err, setErr] = useState('')
  const [busyId, setBusyId] = useState<number | null>(null)

  const reload = async () => {
    const q = activeStoreId ? `?store_id=${activeStoreId}` : ''
    const data = await api<{ items: Session[] }>(`/api/admin/course-sessions${q}`)
    setItems(data.items || [])
  }

  useEffect(() => {
    reload().catch((e) => setErr(e instanceof Error ? e.message : '加载失败'))
  }, [activeStoreId])

  async function confirmSession(id: number, free_visit: boolean) {
    if (free_visit && !window.confirm('标记为本课免次？')) return
    setBusyId(id)
    try {
      await api(`/api/admin/course-sessions/${id}/confirm`, {
        method: 'POST',
        body: JSON.stringify({ free_visit }),
      })
      await reload()
    } catch (e) {
      setErr(e instanceof Error ? e.message : '确认失败')
    } finally {
      setBusyId(null)
    }
  }

  async function cancel(id: number) {
    if (!window.confirm('取消这节课？')) return
    await api(`/api/admin/course-sessions/${id}/cancel`, { method: 'POST', body: '{}' })
    await reload()
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">约课</h1>
      {err && <p className="text-sm text-[var(--danger)]">{err}</p>}
      <ul className="divide-y rounded-xl border bg-[var(--card)]">
        {items.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
            <div className="min-w-0">
              <div className="font-medium">
                {s.title || `约课 #${s.id}`} · {s.teacher_name}
              </div>
              <div className="text-sm text-[var(--muted)]">
                {new Date(s.start_ts * 1000).toLocaleString()} · {courseSessionStatusLabel(s.status)} ·{' '}
                {s.enroll_count}/{s.capacity}
                {s.free_visit ? ' · 免次' : ''} · {s.mode === 'quorum' ? '约满' : '定时'}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {s.status === 'pending' && (
                <>
                  <Button
                    type="button"
                   
                    disabled={busyId === s.id}
                    onClick={() => confirmSession(s.id, false)}
                  >
                    确认（扣次）
                  </Button>
                  <Button
                    type="button"
                   
                    variant="outline"
                    disabled={busyId === s.id}
                    onClick={() => confirmSession(s.id, true)}
                  >
                    确认免次
                  </Button>
                </>
              )}
              {s.status !== 'cancelled' && (
                <Button type="button" variant="outline" onClick={() => cancel(s.id)}>
                  取消
                </Button>
              )}
            </div>
          </li>
        ))}
        {!items.length && <li className="px-4 py-8 text-center text-[var(--muted)]">暂无约课</li>}
      </ul>
    </div>
  )
}
