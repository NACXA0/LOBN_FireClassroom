import { useEffect, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '@/lib/api'
import { senderRoleLabel } from '@/lib/labels'
import { Button } from '@/components/ui'

type Thread = {
  id: number
  user_id: number
  peer_id: number
  last_message_at: number
}

type Msg = {
  id: number
  body: string
  sender_role: string
  created_at: number
  meta?: { type?: string; start_ts?: number; end_ts?: number }
}

export function StoreChatsPage() {
  const [items, setItems] = useState<Thread[]>([])
  const [err, setErr] = useState('')

  useEffect(() => {
    api<{ items: Thread[] }>('/api/admin/chat/threads?kind=store_cs')
      .then((r) => setItems(r.items || []))
      .catch((e) => setErr(e instanceof Error ? e.message : '加载失败'))
  }, [])

  if (err) return <p className="text-[var(--danger)]">{err}</p>

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">到店会话</h1>
      <p className="text-sm text-[var(--muted)]">学员点时段后进入本店客服线程；确认时须扣次或写明免次。</p>
      <ul className="divide-y rounded-xl border bg-[var(--card)]">
        {items.map((t) => (
          <li key={t.id}>
            <Link
              to={`/chats/${t.id}`}
              className="flex items-center justify-between px-4 py-3 hover:bg-[var(--muted)]/10"
            >
              <span>学员 #{t.user_id}</span>
              <span className="text-sm text-[var(--muted)]">
                {t.last_message_at ? new Date(t.last_message_at * 1000).toLocaleString() : ''}
              </span>
            </Link>
          </li>
        ))}
        {!items.length && <li className="px-4 py-8 text-center text-[var(--muted)]">暂无会话</li>}
      </ul>
    </div>
  )
}

export function StoreChatDetailPage() {
  const { id } = useParams()
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [threadUser, setThreadUser] = useState<number | null>(null)
  const [text, setText] = useState('')
  const [free, setFree] = useState(false)
  const [reason, setReason] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const reload = async () => {
    const r = await api<{ thread: Thread; items: Msg[] }>(`/api/admin/chat/threads/${id}/messages`)
    setMsgs(r.items || [])
    setThreadUser(r.thread?.user_id ?? null)
  }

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

  async function grantVisit() {
    if (threadUser == null) return
    if (free && !reason.trim()) {
      setErr('免次须写明原因')
      return
    }
    setBusy(true)
    setErr('')
    try {
      await api('/api/admin/visit-permit', {
        method: 'POST',
        body: JSON.stringify({
          user_id: threadUser,
          free_visit: free,
          reason: reason.trim(),
        }),
      })
      setReason('')
      await reload()
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : '放行失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <Link to="/chats" className="text-sm text-[var(--primary)]">
        ← 会话列表
      </Link>
      {err && <p className="text-sm text-[var(--danger)]">{err}</p>}
      <div className="max-h-[50vh] space-y-3 overflow-y-auto rounded-xl border bg-[var(--card)] p-4">
        {msgs.map((m) => (
          <div key={m.id} className="rounded-lg bg-[var(--muted)]/15 px-3 py-2 text-sm">
            <div className="text-xs text-[var(--muted)]">
              {senderRoleLabel(m.sender_role)} · {new Date(m.created_at * 1000).toLocaleString()}
            </div>
            <div className="mt-1 whitespace-pre-wrap">{m.body}</div>
            {m.meta?.type === 'slot_inquiry' && (
              <div className="mt-1 text-xs text-orange-600">
                时段询价{' '}
                {m.meta.start_ts ? new Date(m.meta.start_ts * 1000).toLocaleString() : ''}
                {m.meta.end_ts ? ` – ${new Date(m.meta.end_ts * 1000).toLocaleTimeString()}` : ''}
              </div>
            )}
          </div>
        ))}
      </div>
      <form onSubmit={send} className="flex gap-2">
        <input
          className="flex-1 rounded-md border px-3 py-2"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="回复学员"
        />
        <Button type="submit" disabled={busy || !text.trim()}>
          发送
        </Button>
      </form>
      <div className="space-y-2 rounded-xl border bg-[var(--card)] p-4">
        <div className="text-sm font-medium">确认到店放行</div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={free} onChange={(e) => setFree(e.target.checked)} />
          免次
        </label>
        {free && (
          <input
            className="w-full rounded-md border px-3 py-2 text-sm"
            placeholder="免次原因（必填）"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        )}
        <Button type="button" disabled={busy || threadUser == null} onClick={grantVisit}>
          {free ? '免次放行' : '扣次放行'}
        </Button>
      </div>
    </div>
  )
}
