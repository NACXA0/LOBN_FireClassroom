import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '@/lib/api'
import { Button } from '@/components/ui'

type Session = {
  id: number
  title: string
  start_ts: number
  status: string
  enroll_count: number
}

type Me = {
  name: string
  status: string
  title: string
  subjects: string
  bound_store_ids: number[]
}

export function TeacherHomePage() {
  const [me, setMe] = useState<Me | null>(null)
  const [sessions, setSessions] = useState<Session[]>([])
  const [err, setErr] = useState('')

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const [m, s] = await Promise.all([
          api<Me>('/api/admin/teacher/me'),
          api<{ items: Session[] }>('/api/admin/course-sessions?mine=1'),
        ])
        if (cancelled) return
        setMe(m)
        setSessions(s.items || [])
      } catch (e) {
        if (!cancelled) setErr(e instanceof Error ? e.message : '加载失败')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  if (err) return <p className="text-[var(--danger)]">{err}</p>
  if (!me) return <p className="text-[var(--muted)]">加载中…</p>

  if (me.status === 'invited') {
    return (
      <div className="mx-auto max-w-lg space-y-4 rounded-xl border bg-[var(--card)] p-6">
        <h1 className="text-lg font-semibold">完成资料</h1>
        <p className="text-sm text-[var(--muted)]">请先完成资料后再使用约课与课件。</p>
        <Button asChild>
          <Link to="/teacher/profile">去填写</Link>
        </Button>
      </div>
    )
  }

  const next = sessions.find((s) => s.status !== 'cancelled' && s.start_ts * 1000 > Date.now())
  const pending = sessions.filter((s) => s.status === 'pending').length

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{me.name}</h1>
          <p className="text-sm text-[var(--muted)]">
            {[me.title, me.subjects].filter(Boolean).join(' · ') || '教师'} · 已绑{' '}
            {me.bound_store_ids.length} 家店
          </p>
        </div>
        <Button asChild>
          <Link to="/teacher/courses?new=1">申请约课</Link>
        </Button>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-xl border bg-[var(--card)] p-4">
          <div className="text-xs text-[var(--muted)]">下一节课</div>
          <div className="mt-1 font-medium">
            {next ? new Date(next.start_ts * 1000).toLocaleString() : '暂无'}
          </div>
        </div>
        <div className="rounded-xl border bg-[var(--card)] p-4">
          <div className="text-xs text-[var(--muted)]">待店长确认</div>
          <div className="mt-1 text-2xl font-semibold">{pending}</div>
        </div>
        <div className="rounded-xl border bg-[var(--card)] p-4">
          <div className="text-xs text-[var(--muted)]">本月开课</div>
          <div className="mt-1 text-2xl font-semibold">
            {sessions.filter((s) => s.status === 'open' || s.status === 'confirmed').length}
          </div>
        </div>
      </div>
      <Link to="/teacher/profile" className="text-sm text-[var(--primary)]">
        资料 ›
      </Link>
    </div>
  )
}
