import { useEffect, useState, type FormEvent } from 'react'
import { Button, FieldLabel, Input, Modal, PageHeader, Section, Toggle } from '@/components/ui'
import { api, getToken } from '@/lib/api'

type Course = { id: number; title: string; cover_url: string; enabled: boolean; sort_order: number }
type Quiz = {
  id: number
  title: string
  course_id: number | null
  require_pack: boolean
  question_count: number
  enabled: boolean
}

async function uploadFile(file: File): Promise<string> {
  const fd = new FormData()
  fd.append('file', file)
  const token = getToken()
  const res = await fetch('/api/admin/uploads', {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: fd,
  })
  const data = await res.json()
  if (!res.ok) throw new Error(data?.detail || '上传失败')
  return data.url as string
}

export function LearnPage() {
  const [courses, setCourses] = useState<Course[]>([])
  const [quizzes, setQuizzes] = useState<Quiz[]>([])
  const [error, setError] = useState('')
  const [courseOpen, setCourseOpen] = useState(false)
  const [matOpen, setMatOpen] = useState(false)
  const [quizOpen, setQuizOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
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
  const [importText, setImportText] = useState(
    'kind,stem,options,answer\nsingle,示例题,选项A|选项B|选项C,0\njudge,是否正确,,0\n',
  )

  async function load() {
    try {
      const [c, q] = await Promise.all([
        api<{ items: Course[] }>('/api/admin/courses'),
        api<{ items: Quiz[] }>('/api/admin/quizzes'),
      ])
      setCourses(c.items || [])
      setQuizzes(q.items || [])
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  async function createCourse(e: FormEvent) {
    e.preventDefault()
    await api('/api/admin/courses', {
      method: 'POST',
      body: JSON.stringify({ title, enabled: true }),
    })
    setCourseOpen(false)
    setTitle('')
    await load()
  }

  async function createMaterial(e: FormEvent) {
    e.preventDefault()
    await api('/api/admin/materials', {
      method: 'POST',
      body: JSON.stringify({
        course_id: courseId,
        title: matTitle,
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
    await load()
  }

  async function createQuiz(e: FormEvent) {
    e.preventDefault()
    await api('/api/admin/quizzes', {
      method: 'POST',
      body: JSON.stringify({
        title: quizTitle,
        course_id: quizCourse ? Number(quizCourse) : null,
        require_pack: quizPack,
        enabled: true,
      }),
    })
    setQuizOpen(false)
    setQuizTitle('')
    await load()
  }

  async function doImport(e: FormEvent) {
    e.preventDefault()
    await api(`/api/admin/quizzes/${importQuizId}/import`, {
      method: 'POST',
      body: JSON.stringify({ text: importText, fmt: 'csv' }),
    })
    setImportOpen(false)
    await load()
  }

  async function toggleCourse(c: Course) {
    await api(`/api/admin/courses/${c.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ ...c, enabled: !c.enabled }),
    })
    await load()
  }

  if (error) return <p className="text-red-600">{error}</p>

  return (
    <div className="space-y-4">
      <PageHeader
        title="学习"
        description="课件与测试。标「需套餐」的资源需有效课程套餐才能打开。"
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => setCourseOpen(true)}>
              新建课程
            </Button>
            <Button variant="outline" onClick={() => setMatOpen(true)}>
              添加课件
            </Button>
            <Button onClick={() => setQuizOpen(true)}>新建测试</Button>
          </div>
        }
      />

      <Section title="课程">
        <ul className="space-y-2">
          {courses.map((c) => (
            <li
              key={c.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] px-3 py-3 text-sm"
            >
              <div>
                <div className="font-medium">
                  #{c.id} {c.title}
                </div>
              </div>
              <label className="flex items-center gap-2">
                <span>{c.enabled ? '上架' : '下架'}</span>
                <Toggle checked={c.enabled} onCheckedChange={() => void toggleCourse(c)} />
              </label>
            </li>
          ))}
          {courses.length === 0 ? <li className="text-[var(--muted)]">还没有课程</li> : null}
        </ul>
      </Section>

      <Section title="测试">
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
                  setImportQuizId(q.id)
                  setImportOpen(true)
                }}
              >
                导入题库
              </Button>
            </li>
          ))}
          {quizzes.length === 0 ? <li className="text-[var(--muted)]">还没有测试</li> : null}
        </ul>
      </Section>

      <Modal open={courseOpen} onOpenChange={setCourseOpen} title="新建课程">
        <form className="space-y-3" onSubmit={(e) => void createCourse(e)}>
          <div>
            <FieldLabel>名称</FieldLabel>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} required />
          </div>
          <Button type="submit">创建</Button>
        </form>
      </Modal>

      <Modal open={matOpen} onOpenChange={setMatOpen} title="添加课件">
        <form className="space-y-3" onSubmit={(e) => void createMaterial(e)}>
          <div>
            <FieldLabel>课程</FieldLabel>
            <select
              className="w-full rounded-md border px-3 py-2 text-sm"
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
            <select
              className="w-full rounded-md border px-3 py-2 text-sm"
              value={matKind}
              onChange={(e) => setMatKind(e.target.value)}
            >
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
                if (!f) return
                void uploadFile(f)
                  .then(setMatUrl)
                  .catch((err) => setError(err instanceof Error ? err.message : '上传失败'))
              }}
            />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <Toggle checked={matPack} onCheckedChange={setMatPack} />
            需套餐
          </label>
          <Button type="submit">创建</Button>
        </form>
      </Modal>

      <Modal open={quizOpen} onOpenChange={setQuizOpen} title="新建测试">
        <form className="space-y-3" onSubmit={(e) => void createQuiz(e)}>
          <div>
            <FieldLabel>标题</FieldLabel>
            <Input value={quizTitle} onChange={(e) => setQuizTitle(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>归属课程（可选）</FieldLabel>
            <select
              className="w-full rounded-md border px-3 py-2 text-sm"
              value={quizCourse}
              onChange={(e) => setQuizCourse(e.target.value)}
            >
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
          <Button type="submit">创建</Button>
        </form>
      </Modal>

      <Modal open={importOpen} onOpenChange={setImportOpen} title="导入题库 CSV">
        <form className="space-y-3" onSubmit={(e) => void doImport(e)}>
          <p className="text-xs text-[var(--muted)]">列：kind/题型, stem/题干, options/选项(|分隔), answer/答案(下标)</p>
          <textarea
            className="min-h-48 w-full rounded-md border px-3 py-2 font-mono text-xs"
            value={importText}
            onChange={(e) => setImportText(e.target.value)}
          />
          <Button type="submit">导入到测试 #{importQuizId}</Button>
        </form>
      </Modal>
    </div>
  )
}
