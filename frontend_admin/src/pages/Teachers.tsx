import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { TableCard, Toolbar } from '@/components/DataTable'
import { Drawer } from '@/components/Drawer'
import { NoteCell } from '@/components/NoteCell'
import { PrivateNote } from '@/components/PrivateNote'
import { TagCell, TagEditor, useTagMap } from '@/components/TagEditor'
import { ShiftWeek, addDays, startOfWeek, weekDays, type GanttShift } from '@/components/ShiftWeek'
import { Button, FieldLabel, Input, Modal, PageHeader, Segmented, Toggle } from '@/components/ui'
import { api } from '@/lib/api'
import { cachedGet } from '@/lib/query'
import { useStore } from '@/lib/storeContext'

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

type Shift = GanttShift & {
  teacher_name: string
  kind: string
  room_id: number
  booked: number
  remaining: number
}

type Draft = {
  teacherId: number
  day: Date
  start: string
  end: string
  capacity: string
}

const selectCls = 'w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm'

function kindLabel(kind: string) {
  return kind === 'guest' ? '空降' : '常驻'
}

function fmtShift(ts: number) {
  return new Date(ts * 1000).toLocaleString('zh-CN', {
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

function combine(day: Date, hm: string) {
  const [h, m] = hm.split(':').map((n) => Number(n))
  const d = new Date(day.getFullYear(), day.getMonth(), day.getDate(), h || 0, m || 0, 0, 0)
  return d.getTime() / 1000
}

export function TeachersPage() {
  const { activeStoreId } = useStore()
  const [segment, setSegment] = useState<'roster' | 'schedule'>('roster')
  const [teachers, setTeachers] = useState<Teacher[]>([])
  const [rosterShifts, setRosterShifts] = useState<Shift[]>([])
  const [weekShifts, setWeekShifts] = useState<Shift[]>([])
  const [weekStart, setWeekStart] = useState(() => startOfWeek(new Date()))
  const [error, setError] = useState('')
  const [active, setActive] = useState<Teacher | null>(null)
  const [editing, setEditing] = useState<Shift | null>(null)
  const [capacity, setCapacity] = useState('12')
  const [draft, setDraft] = useState<Draft | null>(null)
  const [creating, setCreating] = useState(false)
  const [phone, setPhone] = useState('')
  const [name, setName] = useState('')
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState<'resident' | 'guest'>('resident')
  const [featured, setFeatured] = useState(false)
  const [formError, setFormError] = useState('')
  const [q, setQ] = useState('')
  const [kindFilter, setKindFilter] = useState('')
  const [siteFilter, setSiteFilter] = useState('')
  const [flags, setFlags] = useState<Set<number>>(new Set())
  const tagMap = useTagMap(
    'teacher',
    teachers.map((x) => x.id),
  )

  const days = weekDays(weekStart)
  const filteredTeachers = teachers.filter((t) => {
    const needle = q.trim().toLowerCase()
    if (needle && !t.name.toLowerCase().includes(needle) && !(t.title || '').toLowerCase().includes(needle)) {
      return false
    }
    if (kindFilter && t.kind !== kindFilter) return false
    if (siteFilter === 'on' && !t.on_site) return false
    if (siteFilter === 'off' && t.on_site) return false
    if (siteFilter === 'featured' && !t.featured) return false
    return true
  })

  async function loadTeachers() {
    const data = await api<{ items: Teacher[] }>('/api/admin/teachers')
    const list = data.items || []
    setTeachers(list)
    const ids = list.map((t) => t.id)
    if (ids.length) {
      const flagged = await api<{ ids: number[] }>('/api/admin/private-notes/teacher/flags', {
        method: 'POST',
        body: JSON.stringify({ ids }),
      }).catch(() => ({ ids: [] as number[] }))
      setFlags(new Set(flagged.ids || []))
    } else {
      setFlags(new Set())
    }
    return list
  }

  useEffect(() => {
    let cancelled = false
    loadTeachers()
      .then(() => {
        if (!cancelled) setError('')
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : '加载失败')
      })
    api<{ items: Shift[] }>('/api/admin/teacher-shifts')
      .then((data) => {
        if (!cancelled) setRosterShifts(data.items || [])
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (segment !== 'schedule') return
    let cancelled = false
    const from = weekStart.getTime() / 1000
    const to = addDays(weekStart, 7).getTime() / 1000
    api<{ items: Shift[] }>(`/api/admin/teacher-shifts?from_ts=${from}&to_ts=${to}`)
      .then((data) => {
        if (!cancelled) setWeekShifts(data.items || [])
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : '排班加载失败')
      })
    return () => {
      cancelled = true
    }
  }, [segment, weekStart])

  function nextShift(teacherId: number) {
    const now = Date.now() / 1000
    return rosterShifts
      .filter((s) => s.teacher_id === teacherId && s.end_ts > now)
      .sort((a, b) => a.start_ts - b.start_ts)[0]
  }

  function remember(next: Teacher) {
    setTeachers((prev) => prev.map((t) => (t.id === next.id ? { ...t, ...next } : t)))
    setActive(next)
  }

  async function togglePresence(t: Teacher, on_site: boolean) {
    const updated = await api<Teacher>(`/api/admin/teachers/${t.id}/presence`, {
      method: 'POST',
      body: JSON.stringify({ on_site }),
    })
    remember(updated)
  }

  async function toggleFeatured(t: Teacher, value: boolean) {
    const updated = await api<Teacher>(`/api/admin/teachers/${t.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ featured: value }),
    })
    remember(updated)
  }

  async function createTeacher(e: FormEvent) {
    e.preventDefault()
    setFormError('')
    try {
      await api('/api/admin/teachers', {
        method: 'POST',
        body: JSON.stringify({
          phone: phone.trim() || undefined,
          name: name.trim(),
          title: title.trim(),
          kind,
          featured,
          enabled: true,
        }),
      })
      setCreating(false)
      setPhone('')
      setName('')
      setTitle('')
      setFeatured(false)
      await loadTeachers()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '创建失败')
    }
  }

  async function roomId() {
    const listed = await cachedGet<{ items: { id: number; room_id?: number }[] }>('/api/admin/stores')
    const store = listed.items.find((s) => s.id === activeStoreId) || listed.items[0]
    return store?.room_id || 1
  }

  async function createShift(e: FormEvent) {
    e.preventDefault()
    if (!draft) return
    const start_ts = combine(draft.day, draft.start)
    const end_ts = combine(draft.day, draft.end)
    if (end_ts <= start_ts) {
      setFormError('结束时间必须晚于开始时间')
      return
    }
    setFormError('')
    try {
      await api('/api/admin/teacher-shifts', {
        method: 'POST',
        body: JSON.stringify({
          teacher_id: draft.teacherId,
          room_id: await roomId(),
          start_ts,
          end_ts,
          capacity: Math.max(1, Number(draft.capacity) || 1),
        }),
      })
      setDraft(null)
      const from = days[0].getTime() / 1000
      const to = addDays(days[0], 7).getTime() / 1000
      const data = await api<{ items: Shift[] }>(`/api/admin/teacher-shifts?from_ts=${from}&to_ts=${to}`)
      setWeekShifts(data.items || [])
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '排班失败')
    }
  }

  async function saveCapacity() {
    if (!editing) return
    setFormError('')
    try {
      await api(`/api/admin/teacher-shifts/${editing.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ capacity: Math.max(1, Number(capacity) || 1) }),
      })
      setEditing(null)
      const from = days[0].getTime() / 1000
      const to = addDays(days[0], 7).getTime() / 1000
      const data = await api<{ items: Shift[] }>(`/api/admin/teacher-shifts?from_ts=${from}&to_ts=${to}`)
      setWeekShifts(data.items || [])
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '保存失败')
    }
  }

  async function removeShift(id: number) {
    if (!confirm('删除这场排班？')) return
    await api(`/api/admin/teacher-shifts/${id}`, { method: 'DELETE' })
    setEditing(null)
    setWeekShifts((prev) => prev.filter((s) => s.id !== id))
  }

  if (error && !teachers.length) return <p className="text-red-600">{error}</p>

  const range = `${days[0].getMonth() + 1}/${days[0].getDate()} – ${days[6].getMonth() + 1}/${days[6].getDate()}`

  return (
    <div className="space-y-4">
      <PageHeader
        title="老师"
        actions={
          segment === 'roster' ? (
            <Button
              onClick={() => {
                setFormError('')
                setCreating(true)
              }}
            >
              添加
            </Button>
          ) : undefined
        }
      />
      <Segmented
        value={segment}
        onChange={setSegment}
        options={[
          { value: 'roster', label: '名册' },
          { value: 'schedule', label: '排班' },
        ]}
      />
      {error ? <p className="text-sm text-red-600">{error}</p> : null}

      {segment === 'roster' ? (
        <>
          <Toolbar
            q={q}
            onQ={setQ}
            placeholder="姓名 / 头衔"
            onRefresh={() => void loadTeachers().catch(() => {})}
          >
            <Segmented
              value={kindFilter}
              onChange={setKindFilter}
              options={[
                { value: '', label: '全部' },
                { value: 'resident', label: '常驻' },
                { value: 'guest', label: '空降' },
              ]}
            />
            <Segmented
              value={siteFilter}
              onChange={setSiteFilter}
              options={[
                { value: '', label: '状态' },
                { value: 'on', label: '在场' },
                { value: 'off', label: '离岗' },
                { value: 'featured', label: '首页' },
              ]}
            />
          </Toolbar>
          <TableCard
            headers={
              <>
                <th className="px-2 py-2">姓名</th>
                <th className="px-2 py-2">头衔</th>
                <th className="px-2 py-2">类型</th>
                <th className="px-2 py-2">在场</th>
                <th className="px-2 py-2">下一班</th>
                <th className="px-2 py-2">首页</th>
                <th className="px-2 py-2">标签</th>
                <th className="px-2 py-2">备注</th>
                <th className="px-2 py-2">操作</th>
              </>
            }
          >
            {filteredTeachers.map((t) => {
              const upcoming = nextShift(t.id)
              return (
                <tr
                  key={t.id}
                  className="cursor-pointer border-b border-slate-100 hover:bg-[var(--primary-soft)]/40"
                  onClick={() => setActive(t)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') setActive(t)
                  }}
                  tabIndex={0}
                >
                  <td className="px-2 py-2 font-medium">
                    {t.name}
                    {!t.enabled ? <span className="ml-2 text-xs text-[var(--muted)]">停用</span> : null}
                  </td>
                  <td className="px-2 py-2">{t.title || '—'}</td>
                  <td className="px-2 py-2">{kindLabel(t.kind)}</td>
                  <td className="px-2 py-2">{t.on_site ? '在场' : '离岗'}</td>
                  <td className="px-2 py-2">{upcoming ? fmtShift(upcoming.start_ts) : '—'}</td>
                  <td className="px-2 py-2">{t.featured ? '是' : '—'}</td>
                  <td className="px-2 py-2">
                    <TagCell
                      subject="teacher"
                      id={t.id}
                      tags={tagMap.map[String(t.id)]}
                      onChange={(id, tags) => tagMap.setFor(id, tags)}
                    />
                  </td>
                  <td className="px-2 py-2">
                    <NoteCell
                      subject="teacher"
                      id={t.id}
                      flagged={flags.has(t.id)}
                      onFlagChange={(id, has) => {
                        setFlags((prev) => {
                          const next = new Set(prev)
                          if (has) next.add(id)
                          else next.delete(id)
                          return next
                        })
                      }}
                    />
                  </td>
                  <td className="px-2 py-2" onClick={(e) => e.stopPropagation()}>
                    <Button variant="outline" asChild>
                      <Link to={`/teachers/${t.id}`}>详情</Link>
                    </Button>
                  </td>
                </tr>
              )
            })}
            {filteredTeachers.length === 0 ? (
              <tr>
                <td className="px-2 py-4 text-[var(--muted)]" colSpan={9}>
                  {teachers.length ? '无匹配老师' : '还没有老师'}
                </td>
              </tr>
            ) : null}
          </TableCard>
        </>
      ) : (
        <div className="panel p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="text-sm text-[var(--muted)]">{range}</div>
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => setWeekStart((w) => addDays(w, -7))}>
                上一周
              </Button>
              <Button variant="outline" onClick={() => setWeekStart(startOfWeek(new Date()))}>
                本周
              </Button>
              <Button variant="outline" onClick={() => setWeekStart((w) => addDays(w, 7))}>
                下一周
              </Button>
            </div>
          </div>
          {teachers.length ? (
            <ShiftWeek
              rows={teachers.map((t) => ({ id: t.id, name: t.name }))}
              days={days}
              shifts={weekShifts}
              onEmpty={(teacherId, day) => {
                setFormError('')
                setDraft({ teacherId, day, start: '09:00', end: '12:00', capacity: '12' })
              }}
              onShift={(shift) => {
                setFormError('')
                setCapacity(String(shift.capacity))
                setEditing(shift)
              }}
            />
          ) : (
            <p className="text-sm text-[var(--muted)]">先在名册添加老师</p>
          )}
        </div>
      )}

      <Drawer
        open={!!active}
        onOpenChange={(open) => {
          if (!open) setActive(null)
        }}
        title={active?.name || '老师'}
        footer={
          active ? (
            <Button variant="outline" asChild>
              <Link to={`/teachers/${active.id}`}>档案</Link>
            </Button>
          ) : null
        }
      >
        {active ? (
          <div className="space-y-4 text-sm">
            <label className="flex items-center justify-between gap-3">
              <span>在场</span>
              <Toggle checked={active.on_site} onCheckedChange={(v) => void togglePresence(active, v)} />
            </label>
            <label className="flex items-center justify-between gap-3">
              <span>首页展示</span>
              <Toggle checked={active.featured} onCheckedChange={(v) => void toggleFeatured(active, v)} />
            </label>
            <TagEditor
              subject="teacher"
              id={active.id}
              compact
              onChange={(tags) => tagMap.setFor(active.id, tags)}
            />
            <PrivateNote
              subject="teacher"
              id={active.id}
              compact
              onSaved={(has) => {
                setFlags((prev) => {
                  const next = new Set(prev)
                  if (has) next.add(active.id)
                  else next.delete(active.id)
                  return next
                })
              }}
            />
          </div>
        ) : null}
      </Drawer>

      <Drawer
        open={!!editing}
        onOpenChange={(open) => {
          if (!open) setEditing(null)
        }}
        title={editing ? editing.teacher_name || '排班' : '排班'}
        footer={
          editing ? (
            <div className="flex gap-2">
              <Button variant="danger" onClick={() => void removeShift(editing.id)}>
                删除
              </Button>
              <Button onClick={() => void saveCapacity()}>保存</Button>
            </div>
          ) : null
        }
      >
        {editing ? (
          <div className="space-y-3">
            <p className="text-sm text-[var(--muted)]">
              {fmtShift(editing.start_ts)} – {fmtShift(editing.end_ts)}
              {typeof editing.remaining === 'number' ? ` · 余 ${editing.remaining}/${editing.capacity}` : null}
            </p>
            <div>
              <FieldLabel>容量</FieldLabel>
              <Input type="number" min={1} value={capacity} onChange={(e) => setCapacity(e.target.value)} />
            </div>
            {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
          </div>
        ) : null}
      </Drawer>

      <Modal open={creating} onOpenChange={setCreating} title="添加老师">
        <form className="space-y-3" onSubmit={(e) => void createTeacher(e)}>
          <div>
            <FieldLabel>手机号（绑定全局教师身份）</FieldLabel>
            <Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="店长授权必填手机号" />
          </div>
          <div>
            <FieldLabel>姓名</FieldLabel>
            <Input value={name} onChange={(e) => setName(e.target.value)} required={!phone.trim()} />
          </div>
          <div>
            <FieldLabel>头衔</FieldLabel>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div>
            <FieldLabel>类型</FieldLabel>
            <Segmented
              value={kind}
              onChange={setKind}
              options={[
                { value: 'resident', label: '常驻' },
                { value: 'guest', label: '空降' },
              ]}
            />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <Toggle checked={featured} onCheckedChange={setFeatured} />
            首页展示
          </label>
          {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
          <Button type="submit">添加</Button>
        </form>
      </Modal>

      <Modal
        open={!!draft}
        onOpenChange={(open) => {
          if (!open) setDraft(null)
        }}
        title="添加排班"
      >
        {draft ? (
          <form className="space-y-3" onSubmit={(e) => void createShift(e)}>
            <div>
              <FieldLabel>老师</FieldLabel>
              <select
                className={selectCls}
                value={draft.teacherId}
                onChange={(e) => setDraft({ ...draft, teacherId: Number(e.target.value) })}
              >
                {teachers.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </div>
            <p className="text-sm text-[var(--muted)]">
              {draft.day.getMonth() + 1}月{draft.day.getDate()}日
            </p>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <FieldLabel>开始</FieldLabel>
                <Input type="time" value={draft.start} onChange={(e) => setDraft({ ...draft, start: e.target.value })} />
              </div>
              <div>
                <FieldLabel>结束</FieldLabel>
                <Input type="time" value={draft.end} onChange={(e) => setDraft({ ...draft, end: e.target.value })} />
              </div>
            </div>
            <div>
              <FieldLabel>容量</FieldLabel>
              <Input
                type="number"
                min={1}
                value={draft.capacity}
                onChange={(e) => setDraft({ ...draft, capacity: e.target.value })}
              />
            </div>
            {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
            <Button type="submit">添加排班</Button>
          </form>
        ) : null}
      </Modal>
    </div>
  )
}
