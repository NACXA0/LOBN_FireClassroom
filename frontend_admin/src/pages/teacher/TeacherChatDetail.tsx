import { useEffect, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '@/lib/api'
import { senderRoleLabel } from '@/lib/labels'
import { Button } from '@/components/ui'

type Msg = {
  id: number
  body: string
  sender_role: string
  created_at: number
}

export function TeacherChatDetailPage() {
  const { id } = useParams()
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const reload = () =>
    api<{ items: Msg[] }>(`/api/admin/chat/threads/${id}/messages`).then((r) =>
      setMsgs(r.items || []),
    )

  useEffect(() => {
    if (!id) return
    reload().catch((e) => setErr(e instanceof Error ? e.message : '加载失败'))
  }, [id])

  async function send(e: FormEvent) {
    e.preventDefault()
    if (!text.trim() || !id) return
    setBusy(true)
    try {
      await api(`/api/admin/chat/threads/${id}/messages`, {
        method: 'POST',
        body: JSON.stringify({ body: text.trim() }),
      })
      setText('')
      await reload()
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : '发送失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <Link to="/teacher/chats" className="text-sm text-[var(--primary)]">
        ← 会话列表
      </Link>
      {err && <p className="text-sm text-[var(--danger)]">{err}</p>}
      <div className="max-h-[60vh] space-y-3 overflow-y-auto rounded-xl border bg-[var(--card)] p-4">
        {msgs.map((m) => (
          <div
            key={m.id}
            className={`rounded-lg px-3 py-2 text-sm ${
              m.sender_role === 'teacher' ? 'ml-8 bg-[var(--primary)]/10' : 'mr-8 bg-[var(--muted)]/15'
            }`}
          >
            <div className="text-xs text-[var(--muted)]">
              {senderRoleLabel(m.sender_role)} · {new Date(m.created_at * 1000).toLocaleString()}
            </div>
            <div className="mt-1 whitespace-pre-wrap">{m.body}</div>
          </div>
        ))}
        {!msgs.length && <p className="text-center text-[var(--muted)]">暂无消息</p>}
      </div>
      <form onSubmit={send} className="flex gap-2">
        <input
          className="flex-1 rounded-md border px-3 py-2"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="输入回复"
        />
        <Button type="submit" disabled={busy || !text.trim()}>
          发送
        </Button>
      </form>
    </div>
  )
}
