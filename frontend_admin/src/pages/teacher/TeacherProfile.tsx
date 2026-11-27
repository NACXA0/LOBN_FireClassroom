import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '@/lib/api'
import { Button } from '@/components/ui'

type Me = {
  name: string
  title: string
  bio: string
  subjects: string
  status: string
}

export function TeacherProfilePage() {
  const nav = useNavigate()
  const [form, setForm] = useState({ name: '', title: '', bio: '', subjects: '' })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => {
    api<Me>('/api/admin/teacher/me')
      .then((m) =>
        setForm({
          name: m.name || '',
          title: m.title || '',
          bio: m.bio || '',
          subjects: m.subjects || '',
        }),
      )
      .catch((e) => setErr(e instanceof Error ? e.message : '加载失败'))
  }, [])

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      await api('/api/admin/teacher/me', {
        method: 'PATCH',
        body: JSON.stringify(form),
      })
      nav('/teacher')
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : '保存失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={onSubmit} className="mx-auto max-w-lg space-y-4">
      <h1 className="text-xl font-semibold">资料</h1>
      {err && <p className="text-sm text-[var(--danger)]">{err}</p>}
      <label className="block text-sm">
        姓名
        <input
          className="mt-1 w-full rounded-md border px-3 py-2"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          required
        />
      </label>
      <label className="block text-sm">
        头衔
        <input
          className="mt-1 w-full rounded-md border px-3 py-2"
          value={form.title}
          onChange={(e) => setForm({ ...form, title: e.target.value })}
        />
      </label>
      <label className="block text-sm">
        简介
        <textarea
          className="mt-1 w-full rounded-md border px-3 py-2"
          rows={4}
          value={form.bio}
          onChange={(e) => setForm({ ...form, bio: e.target.value })}
        />
      </label>
      <label className="block text-sm">
        擅长（逗号分隔）
        <input
          className="mt-1 w-full rounded-md border px-3 py-2"
          value={form.subjects}
          onChange={(e) => setForm({ ...form, subjects: e.target.value })}
        />
      </label>
      <Button type="submit" disabled={busy}>
        {busy ? '保存中' : '保存'}
      </Button>
    </form>
  )
}
