import { Fragment, useEffect, useState, type FormEvent } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { TableCard } from '@/components/DataTable'
import { QuizQuestionBuilder } from '@/components/InteractiveFields'
import { Button, FieldLabel, Input, Modal, PageHeader, Section, Toggle } from '@/components/ui'
import { api } from '@/lib/api'
import { fetchStaffMe } from '@/lib/staff'
import { uploadFile } from '@/lib/upload'

type Course = { id: number; title: string; cover_url: string; enabled: boolean; sort_order: number }
type Material = {
  id: number
  course_id: number
  title: string
  kind: string
  file_url: string
  require_pack: boolean
}
type Quiz = {
  id: number
  title: string
  course_id: number | null
  require_pack: boolean
  question_count: number
  enabled: boolean
}
type Pack = {
  id: number
  kind: string
  title: string
  price_fen: number
  visit_count: number
  valid_days: number
  course_ids: number[]
  enabled: boolean
}

const selectClass = 'w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm'

const kindLabel: Record<string, string> = {
  pdf: 'PDF',
  word: 'Word',
  ppt: 'PPT',
  images: '图片组',
}

function courseNames(ids: number[] | undefined, courses: Course[]) {
  if (!ids?.length) return '全部'
  return ids.map((id) => courses.find((c) => c.id === id)?.title || `#${id}`).join('、')
}

export function LearnPage() {
  const [courses, setCourses] = useState<Course[]>([])
  const [packs, setPacks] = useState<Pack[]>([])
  const [quizzes, setQuizzes] = useState<Quiz[]>([])
  const [materials, setMaterials] = useState<Record<number, Material[]>>({})
  const [expanded, setExpanded] = useState<number | null>(null)
  const [loadingId, setLoadingId] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [formError, setFormError] = useState('')
  const [canEdit, setCanEdit] = useState(false)
  const [busy, setBusy] = useState(false)

  const [packOpen, setPackOpen] = useState(false)
  const [courseOpen, setCourseOpen] = useState(false)
  const [matOpen, setMatOpen] = useState(false)
  const [quizOpen, setQuizOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)

  const [packTitle, setPackTitle] = useState('')
  const [packPrice, setPackPrice] = useState('30')
  const [packVisits, setPackVisits] = useState('0')
  const [packDays, setPackDays] = useState('30')
  const [packCourses, setPackCourses] = useState<number[]>([])
  const [packEnabled, setPackEnabled] = useState(true)

  const [title, setTitle] = useState('')
  const [courseId, setCourseId] = useState(0)
  const [matTitle, setMatTitle] = useState('')
  const [matKind, setMatKind] = useState('pdf')
  const [matUrl, setMatUrl] = useState('')
  const [matPack, setMatPack] = useState(false)
  const [quizTitle, setQuizTitle] = useState('')
  const [quizPack, setQuizPack] = useState(false)
  const [quizCourse, setQuizCourse] = useState('')
  const [importQuizId, setImportQuizId] = useState(0)

  async function load() {
    const [c, q, p, me] = await Promise.all([
      api<{ items: Course[] }>('/api/admin/courses'),
      api<{ items: Quiz[] }>('/api/admin/quizzes'),
      api<{ items: Pack[] }>('/api/admin/products'),
      fetchStaffMe().catch(() => null),
    ])
    setCourses(c.items || [])
    setQuizzes(q.items || [])
    setPacks((p.items || []).filter((item) => item.kind === 'course_pack'))
    setCanEdit(me ? !!me.can_edit_price || !!me.legacy : true)
  }

  useEffect(() => {
    load().catch((e) => setError(e instanceof Error ? e.message : '加载失败'))
  }, [])

  async function refreshMaterials(id: number) {
    const d = await api<{ items: Material[] }>(`/api/admin/courses/${id}/materials`)
    setMaterials((prev) => ({ ...prev, [id]: d.items || [] }))
  }

  async function toggleExpand(id: number) {
    if (expanded === id) {
      setExpanded(null)
      return
    }
    setExpanded(id)
    if (materials[id]) return
    setLoadingId(id)
    try {
      await refreshMaterials(id)
    } catch (e) {
      setError(e instanceof Error ? e.message : '课件加载失败')
    } finally {
      setLoadingId(null)
    }
  }

  async function createPack(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setFormError('')
    try {
      await api('/api/admin/products', {
        method: 'POST',
        body: JSON.stringify({
          kind: 'course_pack',
          title: packTitle.trim(),
          price_fen: Math.round(Number(packPrice) * 100) || 0,
          visit_count: Number(packVisits) || 0,
          valid_days: Number(packDays) || 1,
          daily_visits: 0,
          course_ids: packCourses,
          store_ids: [],
          enabled: packEnabled,
        }),
      })
      setPackOpen(false)
      setPackTitle('')
      setPackCourses([])
      setPackEnabled(true)
      await load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '创建失败')
    } finally {
      setBusy(false)
    }
  }

  async function togglePack(p: Pack) {
    await api(`/api/admin/products/${p.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled: !p.enabled }),
    })
    await load()
  }

  async function createCourse(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setFormError('')
    try {
      await api('/api/admin/courses', {
        method: 'POST',
        body: JSON.stringify({ title: title.trim(), enabled: true }),
      })
      setCourseOpen(false)
      setTitle('')
      await load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '创建失败')
    } finally {
      setBusy(false)
    }
  }

  async function createMaterial(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setFormError('')
    try {
      await api('/api/admin/materials', {
        method: 'POST',
        body: JSON.stringify({
          course_id: courseId,
          title: matTitle.trim(),
          kind: matKind,
          file_url: matUrl,
          image_urls: [],
          require_pack: matPack,
          enabled: true,
        }),
      })
      setMatOpen(false)
      setMatTitle('')
      setMatUrl('')
      await refreshMaterials(courseId)
      setExpanded(courseId)
      await load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '创建失败')
    } finally {
      setBusy(false)
    }
  }

  async function createQuiz(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setFormError('')
    try {
      await api('/api/admin/quizzes', {
        method: 'POST',
        body: JSON.stringify({
          title: quizTitle.trim(),
          course_id: quizCourse ? Number(quizCourse) : null,
          require_pack: quizPack,
          enabled: true,
        }),
      })
      setQuizOpen(false)
      setQuizTitle('')
      await load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '创建失败')
    } finally {
      setBusy(false)
    }
  }

  async function doImport(text: string) {
    setBusy(true)
    setFormError('')
    try {
      await api(`/api/admin/quizzes/${importQuizId}/import`, {
        method: 'POST',
        body: JSON.stringify({ text, fmt: 'csv' }),
      })
      setImportOpen(false)
      await load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '导入失败')
    } finally {
      setBusy(false)
    }
  }

  async function toggleCourse(c: Course) {
    await api(`/api/admin/courses/${c.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        title: c.title,
        cover_url: c.cover_url,
        sort_order: c.sort_order,
        enabled: !c.enabled,
      }),
    })
    await load()
  }

  function openMaterial(id: number) {
    setFormError('')
    setCourseId(id)
    setMatOpen(true)
  }

  function togglePackCourse(id: number) {
    setPackCourses((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]))
  }

  return (
    <div className="space-y-4">
      <PageHeader title="学习" />
      {error ? <p className="text-sm text-red-600">{error}</p> : null}

      <Section title="学习套餐">
        {canEdit ? (
          <div className="flex justify-end">
            <Button
              onClick={() => {
                setFormError('')
                setPackOpen(true)
              }}
            >
              新建
            </Button>
          </div>
        ) : null}
        <TableCard
          headers={
            <>
              <th className="px-3 py-2 font-medium">名称</th>
              <th className="px-3 py-2 font-medium">价格</th>
              <th className="px-3 py-2 font-medium">最高次数</th>
              <th className="px-3 py-2 font-medium">有效天数</th>
              <th className="px-3 py-2 font-medium">课程</th>
              <th className="px-3 py-2 font-medium">上架</th>
            </>
          }
        >
          {packs.length === 0 ? (
            <tr>
              <td className="px-3 py-4 text-[var(--muted)]" colSpan={6}>
                还没有学习套餐
              </td>
            </tr>
          ) : (
            packs.map((p) => (
              <tr key={p.id} className="border-b border-[var(--border)]/70">
                <td className="px-3 py-2.5">{p.title}</td>
                <td className="px-3 py-2.5">¥{(p.price_fen / 100).toFixed(2)}</td>
                <td className="px-3 py-2.5">{p.visit_count}</td>
                <td className="px-3 py-2.5">{p.valid_days}</td>
                <td className="px-3 py-2.5 text-[var(--muted)]">{courseNames(p.course_ids, courses)}</td>
                <td className="px-3 py-2.5">
                  {canEdit ? (
                    <span className="inline-flex items-center gap-2">
                      <span>{p.enabled ? '上架' : '下架'}</span>
                      <Toggle checked={p.enabled} onCheckedChange={() => void togglePack(p)} />
                    </span>
                  ) : (
                    <span className="text-[var(--muted)]">{p.enabled ? '上架' : '下架'}</span>
                  )}
                </td>
              </tr>
            ))
          )}
        </TableCard>
      </Section>

      <Section title="课程">
        <div className="flex justify-end gap-2">
          <Button
            variant="outline"
            onClick={() => {
              setFormError('')
              setCourseOpen(true)
            }}
          >
            新建课程
          </Button>
          <Button
            variant="outline"
            onClick={() => {
              setFormError('')
              setCourseId(expanded || 0)
              setMatOpen(true)
            }}
          >
            添加课件
          </Button>
        </div>
        <TableCard
          headers={
            <>
              <th className="px-3 py-2 font-medium">名称</th>
              <th className="px-3 py-2 font-medium">上架</th>
            </>
          }
        >
          {courses.length === 0 ? (
            <tr>
              <td className="px-3 py-4 text-[var(--muted)]" colSpan={2}>
                还没有课程
              </td>
            </tr>
          ) : (
            courses.map((c) => (
              <Fragment key={c.id}>
                <tr
                  className="cursor-pointer border-b border-[var(--border)]/70 hover:bg-[var(--primary-soft)]/40"
                  aria-expanded={expanded === c.id}
                  onClick={() => void toggleExpand(c.id)}
                >
                  <td className="px-3 py-2.5">
                    <span className="inline-flex items-center gap-2">
                      {expanded === c.id ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                      {c.title}
                    </span>
                  </td>
                  <td className="px-3 py-2.5" onClick={(e) => e.stopPropagation()}>
                    <span className="inline-flex items-center gap-2">
                      <span>{c.enabled ? '上架' : '下架'}</span>
                      <Toggle checked={c.enabled} onCheckedChange={() => void toggleCourse(c)} />
                    </span>
                  </td>
                </tr>
                {expanded === c.id ? (
                  <tr className="border-b border-[var(--border)]/70">
                    <td className="px-3 py-3" colSpan={2}>
                      {loadingId === c.id && !materials[c.id] ? (
                        <p className="text-sm text-[var(--muted)]">加载中…</p>
                      ) : (
                        <ul className="space-y-2">
                          {(materials[c.id] || []).length === 0 ? (
                            <li className="text-sm text-[var(--muted)]">还没有课件</li>
                          ) : (
                            (materials[c.id] || []).map((m) => (
                              <li key={m.id} className="flex flex-wrap items-center gap-2 text-sm">
                                <span className="font-medium">{m.title}</span>
                                <span className="text-[var(--muted)]">{kindLabel[m.kind] || m.kind}</span>
                                {m.require_pack ? (
                                  <span className="rounded-full bg-[var(--primary-soft)] px-2 py-0.5 text-xs text-[var(--primary)]">
                                    需套餐
                                  </span>
                                ) : (
                                  <span className="text-xs text-[var(--muted)]">免费</span>
                                )}
                              </li>
                            ))
                          )}
                          <li>
                            <Button variant="outline" type="button" onClick={() => openMaterial(c.id)}>
                              添加课件
                            </Button>
                          </li>
                        </ul>
                      )}
                    </td>
                  </tr>
                ) : null}
              </Fragment>
            ))
          )}
        </TableCard>
      </Section>

      <Section title="测验">
        <div className="flex justify-end">
          <Button
            onClick={() => {
              setFormError('')
              setQuizOpen(true)
            }}
          >
            新建测验
          </Button>
        </div>
        <ul className="space-y-2">
          {quizzes.map((q) => (
            <li
              key={q.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] px-3 py-3 text-sm"
            >
              <div>
                <div className="font-medium">{q.title}</div>
                <div className="text-[var(--muted)]">
                  {q.question_count} 题
                  {q.require_pack ? ' · 需套餐' : ' · 免费'}
                  {q.course_id ? ` · 课程 #${q.course_id}` : ''}
                </div>
              </div>
              <Button
                variant="outline"
                onClick={() => {
                  setFormError('')
                  setImportQuizId(q.id)
                  setImportOpen(true)
                }}
              >
                导入题库
              </Button>
            </li>
          ))}
          {quizzes.length === 0 ? <li className="text-[var(--muted)]">还没有测验</li> : null}
        </ul>
      </Section>

      <Modal open={packOpen} onOpenChange={setPackOpen} title="新建学习套餐">
        <form className="space-y-3" onSubmit={(e) => void createPack(e)}>
          <div>
            <FieldLabel>名称</FieldLabel>
            <Input value={packTitle} onChange={(e) => setPackTitle(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>价格（元）</FieldLabel>
            <Input type="number" min={0} step="0.01" value={packPrice} onChange={(e) => setPackPrice(e.target.value)} />
          </div>
          <div>
            <FieldLabel>最高次数</FieldLabel>
            <Input type="number" min={0} value={packVisits} onChange={(e) => setPackVisits(e.target.value)} />
          </div>
          <div>
            <FieldLabel>有效天数</FieldLabel>
            <Input type="number" min={1} value={packDays} onChange={(e) => setPackDays(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>课程（不选则全部）</FieldLabel>
            <div className="max-h-40 space-y-1 overflow-auto rounded-lg border border-[var(--border)] p-2">
              {courses.length === 0 ? (
                <p className="text-sm text-[var(--muted)]">还没有课程</p>
              ) : (
                courses.map((c) => (
                  <label key={c.id} className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={packCourses.includes(c.id)}
                      onChange={() => togglePackCourse(c.id)}
                    />
                    {c.title}
                  </label>
                ))
              )}
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <Toggle checked={packEnabled} onCheckedChange={setPackEnabled} />
            上架
          </label>
          {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
          <Button type="submit" disabled={busy}>
            {busy ? '创建中…' : '创建'}
          </Button>
        </form>
      </Modal>

      <Modal open={courseOpen} onOpenChange={setCourseOpen} title="新建课程">
        <form className="space-y-3" onSubmit={(e) => void createCourse(e)}>
          <div>
            <FieldLabel>名称</FieldLabel>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} required />
          </div>
          {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
          <Button type="submit" disabled={busy}>
            {busy ? '创建中…' : '创建'}
          </Button>
        </form>
      </Modal>

      <Modal open={matOpen} onOpenChange={setMatOpen} title="添加课件">
        <form className="space-y-3" onSubmit={(e) => void createMaterial(e)}>
          <div>
            <FieldLabel>课程</FieldLabel>
            <select
              className={selectClass}
              value={courseId || ''}
              onChange={(e) => setCourseId(Number(e.target.value))}
              required
            >
              <option value="">选择</option>
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
          </div>
          <div>
            <FieldLabel>标题</FieldLabel>
            <Input value={matTitle} onChange={(e) => setMatTitle(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>类型</FieldLabel>
            <select className={selectClass} value={matKind} onChange={(e) => setMatKind(e.target.value)}>
              <option value="pdf">PDF</option>
              <option value="word">Word</option>
              <option value="ppt">PPT</option>
              <option value="images">图片组</option>
            </select>
          </div>
          <div>
            <FieldLabel>文件</FieldLabel>
            <Input value={matUrl} onChange={(e) => setMatUrl(e.target.value)} placeholder="/uploads/..." />
            <input
              type="file"
              className="mt-2 text-sm"
              onChange={(e) => {
                const f = e.target.files?.[0]
                e.target.value = ''
                if (!f) return
                void uploadFile(f)
                  .then(setMatUrl)
                  .catch((err) => setFormError(err instanceof Error ? err.message : '上传失败'))
              }}
            />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <Toggle checked={matPack} onCheckedChange={setMatPack} />
            需套餐
          </label>
          {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
          <Button type="submit" disabled={busy}>
            {busy ? '创建中…' : '创建'}
          </Button>
        </form>
      </Modal>

      <Modal open={quizOpen} onOpenChange={setQuizOpen} title="新建测验">
        <form className="space-y-3" onSubmit={(e) => void createQuiz(e)}>
          <div>
            <FieldLabel>标题</FieldLabel>
            <Input value={quizTitle} onChange={(e) => setQuizTitle(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>归属课程（可选）</FieldLabel>
            <select className={selectClass} value={quizCourse} onChange={(e) => setQuizCourse(e.target.value)}>
              <option value="">无</option>
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <Toggle checked={quizPack} onCheckedChange={setQuizPack} />
            需套餐
          </label>
          {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
          <Button type="submit" disabled={busy}>
            {busy ? '创建中…' : '创建'}
          </Button>
        </form>
      </Modal>

      <Modal open={importOpen} onOpenChange={setImportOpen} title={`导入题目 · 测验 #${importQuizId}`}>
        <div className="space-y-3">
          <QuizQuestionBuilder busy={busy} onImport={doImport} />
          {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
        </div>
      </Modal>
    </div>
  )
}
