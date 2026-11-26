import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { PrivateNote } from '@/components/PrivateNote'
import { TagEditor } from '@/components/TagEditor'
import { ShiftWeek, addDays, startOfWeek, weekDays } from '@/components/ShiftWeek'
import { Button, FieldLabel, Input, PageHeader, Section, Textarea, Toggle } from '@/components/ui'
import { api } from '@/lib/api'

type Teacher = {
  id: number
  name: string
  title: string
  avatar_url: string
  kind: string
  bio: string
  featured: boolean
  enabled: boolean
  on_site: boolean
}

type Shift = {
  id: number
  teacher_id: number
  start_ts: number
  end_ts: number
  capacity: number
  booked?: number
  remaining?: number
}

const selectCls = 'w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm'

export function TeacherDetailPage() {
  const { id = '' } = useParams()
  const teacherId = Number(id)
  const [teacher, setTeacher] = useState<Teacher | null>(null)
  const [name, setName] = useState('')
  const [title, setTitle] = useState('')
  const [bio, setBio] = useState('')
  const [kind, setKind] = useState<'resident' | 'guest'>('resident')
  const [enabled, setEnabled] = useState(true)
  const [featured, setFeatured] = useState(false)
  const [onSite, setOnSite] = useState(false)
  const [shifts, setShifts] = useState<Shift[]>([])
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const origin = startOfWeek(new Date())
  const weeks = [0, 1, 2, 3].map((i) => weekDays(addDays(origin, i * 7)))

  useEffect(() => {
    if (!Number.isInteger(teacherId) || teacherId <= 0) {
      setError('老师不存在')
      return
    }
    let cancelled = false
    api<{ items: Teacher[] }>('/api/admin/teachers')
      .then((data) => {
        if (cancelled) return
        const row = (data.items || []).find((t) => t.id === teacherId)
        if (!row) {
          setError('老师不存在')
          return
        }
        setTeacher(row)
        setName(row.name)
        setTitle(row.title || '')
        setBio(row.bio || '')
        setKind(row.kind === 'guest' ? 'guest' : 'resident')
        setEnabled(row.enabled)
        setFeatured(!!row.featured)
        setOnSite(!!row.on_site)
        setError('')
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : '加载失败')
      })
    const from = origin.getTime() / 1000
    const to = addDays(origin, 28).getTime() / 1000
    api<{ items: Shift[] }>(`/api/admin/teacher-shifts?from_ts=${from}&to_ts=${to}&teacher_id=${teacherId}`)
      .then((data) => {
        if (!cancelled) setShifts(data.items || [])
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [teacherId])

  const performance = useMemo(() => {
    const now = Date.now() / 1000
    const past = shifts.filter((s) => s.end_ts <= now)
    const upcoming = shifts.filter((s) => s.end_ts > now)
    const capacity = past.reduce((n, s) => n + (s.capacity || 0), 0)
    const booked = past.reduce((n, s) => {
      if (typeof s.booked === 'number') return n + s.booked
      const cap = s.capacity || 0
      const rem = s.remaining ?? cap
      return n + Math.max(0, cap - rem)
    }, 0)
    const hours = past.reduce((n, s) => n + Math.max(0, s.end_ts - s.start_ts) / 3600, 0)
    const util = capacity > 0 ? Math.round((booked / capacity) * 100) : 0
    return {
      pastCount: past.length,
      upcomingCount: upcoming.length,
      booked,
      capacity,
      hours: Math.round(hours * 10) / 10,
      util,
    }
  }, [shifts])

  async function save(e: FormEvent) {
    e.preventDefault()
    setSaved('')
    setError('')
    try {
      const updated = await api<Teacher>(`/api/admin/teachers/${teacherId}`, {
        method: 'PATCH',
        body: JSON.stringify({
          name: name.trim(),
          title: title.trim(),
          bio: bio.trim(),
          kind,
          enabled,
          featured,
        }),
      })
      setTeacher(updated)
      setFeatured(!!updated.featured)
      setSaved('已保存')
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存失败')
    }
  }

  async function setPresence(value: boolean) {
    const updated = await api<Teacher>(`/api/admin/teachers/${teacherId}/presence`, {
      method: 'POST',
      body: JSON.stringify({ on_site: value }),
    })
    setOnSite(!!updated.on_site)
    setTeacher(updated)
  }

  async function setFeaturedQuick(value: boolean) {
    setFeatured(value)
    try {
      const updated = await api<Teacher>(`/api/admin/teachers/${teacherId}`, {
        method: 'PATCH',
        body: JSON.stringify({ featured: value }),
      })
      setTeacher(updated)
      setFeatured(!!updated.featured)
    } catch (err) {
      setFeatured(!value)
      setError(err instanceof Error ? err.message : '更新失败')
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title={teacher?.name || (id ? `老师 #${id}` : '老师')}
        actions={
          <Button variant="outline" asChild>
            <Link to="/teachers">返回</Link>
          </Button>
        }
      />
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
      <div className="space-y-4">
          <Section title="资料">
            <form className="space-y-3" onSubmit={(e) => void save(e)}>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <FieldLabel>姓名</FieldLabel>
                  <Input value={name} onChange={(e) => setName(e.target.value)} required />
                </div>
                <div>
                  <FieldLabel>头衔</FieldLabel>
                  <Input value={title} onChange={(e) => setTitle(e.target.value)} />
                </div>
              </div>
              <div>
                <FieldLabel>类型</FieldLabel>
                <select className={selectCls} value={kind} onChange={(e) => setKind(e.target.value as 'resident' | 'guest')}>
                  <option value="resident">常驻</option>
                  <option value="guest">空降</option>
                </select>
              </div>
              <div>
                <FieldLabel>简介</FieldLabel>
                <Textarea rows={4} value={bio} onChange={(e) => setBio(e.target.value)} />
              </div>
              <label className="flex items-center gap-2 text-sm">
                <Toggle checked={enabled} onCheckedChange={setEnabled} />
                启用
              </label>
              <div className="flex items-center gap-3">
                <Button type="submit">保存</Button>
                {saved ? <span className="text-sm text-[var(--muted)]">{saved}</span> : null}
              </div>
            </form>
          </Section>

          <Section title="小程序展示">
            <p className="mb-3 text-sm text-[var(--muted)]">控制学员端看到的老师卡片信息。</p>
            <div className="space-y-3 text-sm">
              <label className="flex items-center justify-between gap-3">
                <span>
                  首页展示
                  <span className="mt-0.5 block text-xs text-[var(--muted)]">开启后出现在小程序首页老师区</span>
                </span>
                <Toggle checked={featured} onCheckedChange={(v) => void setFeaturedQuick(v)} />
              </label>
              <dl className="grid gap-2 rounded-lg border border-[var(--border)] px-3 py-2 sm:grid-cols-2">
                <div>
                  <dt className="text-[var(--muted)]">展示名</dt>
                  <dd>{name || '—'}</dd>
                </div>
                <div>
                  <dt className="text-[var(--muted)]">头衔</dt>
                  <dd>{title || '—'}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-[var(--muted)]">简介预览</dt>
                  <dd className="whitespace-pre-wrap">{bio || '—'}</dd>
                </div>
                <div>
                  <dt className="text-[var(--muted)]">状态</dt>
                  <dd>{enabled ? (featured ? '首页可见' : '名册可见') : '已停用'}</dd>
                </div>
              </dl>
            </div>
          </Section>

          <Section title="在场">
            <label className="flex items-center justify-between gap-3 text-sm">
              <span>{onSite ? '在场' : '离岗'}</span>
              <Toggle checked={onSite} onCheckedChange={(v) => void setPresence(v)} />
            </label>
          </Section>

          <Section title="近四周绩效">
            <dl className="grid gap-3 text-sm sm:grid-cols-3">
              <div className="rounded-lg bg-[var(--bg)] px-3 py-2">
                <dt className="text-[var(--muted)]">已完成班次</dt>
                <dd className="text-lg font-medium">{performance.pastCount}</dd>
              </div>
              <div className="rounded-lg bg-[var(--bg)] px-3 py-2">
                <dt className="text-[var(--muted)]">即将到来</dt>
                <dd className="text-lg font-medium">{performance.upcomingCount}</dd>
              </div>
              <div className="rounded-lg bg-[var(--bg)] px-3 py-2">
                <dt className="text-[var(--muted)]">课时（小时）</dt>
                <dd className="text-lg font-medium">{performance.hours}</dd>
              </div>
              <div className="rounded-lg bg-[var(--bg)] px-3 py-2 sm:col-span-2">
                <dt className="text-[var(--muted)]">满座率（已结束班次）</dt>
                <dd className="text-lg font-medium">
                  {performance.capacity
                    ? `${performance.util}%（${performance.booked}/${performance.capacity}）`
                    : '—'}
                </dd>
              </div>
              <div className="rounded-lg bg-[var(--bg)] px-3 py-2">
                <dt className="text-[var(--muted)]">当前</dt>
                <dd className="text-lg font-medium">{onSite ? '在场' : '离岗'}</dd>
              </div>
            </dl>
          </Section>

          <Section title="四周排班">
            <div className="space-y-4">
              {weeks.map((days) => (
                <div key={days[0].getTime()}>
                  <div className="mb-1 text-xs text-[var(--muted)]">
                    {days[0].getMonth() + 1}/{days[0].getDate()} – {days[6].getMonth() + 1}/{days[6].getDate()}
                  </div>
                  <ShiftWeek
                    rows={[{ id: teacherId, name: teacher?.name || '老师' }]}
                    days={days}
                    shifts={shifts}
                  />
                </div>
              ))}
            </div>
          </Section>
          {Number.isInteger(teacherId) && teacherId > 0 ? (
            <>
              <TagEditor subject="teacher" id={teacherId} />
              <PrivateNote subject="teacher" id={teacherId} />
            </>
          ) : null}
      </div>
    </div>
  )
}
