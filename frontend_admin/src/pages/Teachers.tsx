import { useCallback, useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { Button, FieldLabel, Input, PageHeader, Section } from '@/components/ui'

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
  since_ts: number
}

type Shift = {
  id: number
  teacher_id: number
  teacher_name: string
  kind: string
  room_id: number
  start_ts: number
  end_ts: number
  capacity: number
  booked: number
  remaining: number
}

function fmt(ts: number) {
  const d = new Date(ts * 1000)
  return d.toLocaleString('zh-CN', { hour12: false })
}

function toLocalInput(ts: number) {
  const d = new Date(ts * 1000)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function TeachersPage() {
  const [teachers, setTeachers] = useState<Teacher[]>([])
  const [shifts, setShifts] = useState<Shift[]>([])
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [name, setName] = useState('')
  const [kind, setKind] = useState<'resident' | 'guest'>('resident')
  const [featured, setFeatured] = useState(false)
  const [shiftTeacherId, setShiftTeacherId] = useState<number | ''>('')
  const [startLocal, setStartLocal] = useState(() => toLocalInput(Date.now() / 1000 + 3600))
  const [endLocal, setEndLocal] = useState(() => toLocalInput(Date.now() / 1000 + 7200))
  const [capacity, setCapacity] = useState(12)

  const reload = useCallback(async () => {
    try {
      const [t, s] = await Promise.all([
        api<{ items: Teacher[] }>('/api/admin/teachers'),
        api<{ items: Shift[] }>('/api/admin/teacher-shifts'),
      ])
      setTeachers(t.items)
      setShifts(s.items)
      if (!shiftTeacherId && t.items[0]) setShiftTeacherId(t.items[0].id)
      setError('')
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }, [shiftTeacherId])

  useEffect(() => {
    void reload()
  }, [reload])

  async function createTeacher() {
    if (!name.trim()) return
    await api('/api/admin/teachers', {
      method: 'POST',
      body: JSON.stringify({ name: name.trim(), kind, featured, enabled: true }),
    })
    setName('')
    setMsg('老师已创建')
    await reload()
  }

  async function togglePresence(t: Teacher) {
    await api(`/api/admin/teachers/${t.id}/presence`, {
      method: 'POST',
      body: JSON.stringify({ on_site: !t.on_site }),
    })
    setMsg(t.on_site ? '已离岗' : '已到岗')
    await reload()
  }

  async function toggleFeatured(t: Teacher) {
    await api(`/api/admin/teachers/${t.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ featured: !t.featured }),
    })
    await reload()
  }

  async function createShift() {
    if (!shiftTeacherId) return
    const start_ts = new Date(startLocal).getTime() / 1000
    const end_ts = new Date(endLocal).getTime() / 1000
    await api('/api/admin/teacher-shifts', {
      method: 'POST',
      body: JSON.stringify({
        teacher_id: shiftTeacherId,
        room_id: 1,
        start_ts,
        end_ts,
        capacity,
      }),
    })
    setMsg('排班已创建')
    await reload()
  }

  async function removeShift(id: number) {
    await api(`/api/admin/teacher-shifts/${id}`, { method: 'DELETE' })
    await reload()
  }

  if (error) return <p className="text-red-600">{error}</p>

  return (
    <div className="space-y-5">
      <PageHeader title="老师" description="常驻 / 空降、排班容量、到岗状态。在场只来自手动到岗。" />
      {msg ? <p className="text-sm text-[var(--muted)]">{msg}</p> : null}

      <Section title="老师列表">
        <div className="space-y-2">
          {teachers.map((t) => (
            <div
              key={t.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/5 bg-white/5 px-3 py-2"
            >
              <div>
                <div className="font-medium">
                  {t.name}{' '}
                  <span className="text-xs text-[var(--muted)]">
                    {t.kind === 'guest' ? '空降' : '常驻'}
                    {t.featured ? ' · 首页展示' : ''}
                    {t.on_site ? ' · 在场' : ''}
                  </span>
                </div>
                {t.title ? <div className="text-xs text-[var(--muted)]">{t.title}</div> : null}
              </div>
              <div className="flex gap-2">
                <Button variant="ghost" onClick={() => void toggleFeatured(t)}>
                  {t.featured ? '取消展示' : '首页展示'}
                </Button>
                <Button onClick={() => void togglePresence(t)}>{t.on_site ? '离岗' : '到岗'}</Button>
              </div>
            </div>
          ))}
          {!teachers.length ? <p className="text-sm text-[var(--muted)]">还没有老师</p> : null}
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          <div className="sm:col-span-2">
            <FieldLabel>姓名</FieldLabel>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="王老师" />
          </div>
          <div>
            <FieldLabel>类型</FieldLabel>
            <select
              className="h-10 w-full rounded-md border border-white/10 bg-transparent px-2"
              value={kind}
              onChange={(e) => setKind(e.target.value as 'resident' | 'guest')}
            >
              <option value="resident">常驻</option>
              <option value="guest">空降</option>
            </select>
          </div>
          <div className="flex items-end gap-2">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={featured} onChange={(e) => setFeatured(e.target.checked)} />
              首页展示
            </label>
            <Button onClick={() => void createTeacher()}>添加</Button>
          </div>
        </div>
      </Section>

      <Section title="排班" description="容量决定同场可约人数；满员返回「本场已满」。">
        <div className="grid gap-3 sm:grid-cols-5">
          <div>
            <FieldLabel>老师</FieldLabel>
            <select
              className="h-10 w-full rounded-md border border-white/10 bg-transparent px-2"
              value={shiftTeacherId}
              onChange={(e) => setShiftTeacherId(Number(e.target.value))}
            >
              {teachers.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <FieldLabel>开始</FieldLabel>
            <Input type="datetime-local" value={startLocal} onChange={(e) => setStartLocal(e.target.value)} />
          </div>
          <div>
            <FieldLabel>结束</FieldLabel>
            <Input type="datetime-local" value={endLocal} onChange={(e) => setEndLocal(e.target.value)} />
          </div>
          <div>
            <FieldLabel>容量</FieldLabel>
            <Input
              type="number"
              min={1}
              value={capacity}
              onChange={(e) => setCapacity(Number(e.target.value) || 1)}
            />
          </div>
          <div className="flex items-end">
            <Button onClick={() => void createShift()}>添加排班</Button>
          </div>
        </div>
        <div className="mt-4 space-y-2">
          {shifts.map((s) => (
            <div
              key={s.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/5 px-3 py-2 text-sm"
            >
              <div>
                {s.teacher_name} · {fmt(s.start_ts)} – {fmt(s.end_ts)} · 余 {s.remaining}/{s.capacity}
              </div>
              <Button variant="ghost" onClick={() => void removeShift(s.id)}>
                删除
              </Button>
            </div>
          ))}
        </div>
      </Section>
    </div>
  )
}
