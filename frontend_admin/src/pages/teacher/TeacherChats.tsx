import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '@/lib/api'

type Thread = {
  id: number
  user_id: number
  peer_id: number
  last_message_at: number
}

export function TeacherChatsPage() {
  const [items, setItems] = useState<Thread[]>([])
  const [err, setErr] = useState('')

  useEffect(() => {
    api<{ items: Thread[] }>('/api/admin/chat/threads?kind=teacher')
      .then((r) => setItems(r.items || []))
      .catch((e) => setErr(e instanceof Error ? e.message : '加载失败'))
  }, [])

  if (err) return <p className="text-[var(--danger)]">{err}</p>

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">学员会话</h1>
      <ul className="divide-y rounded-xl border bg-[var(--card)]">
        {items.map((t) => (
          <li key={t.id}>
            <Link
              to={`/teacher/chats/${t.id}`}
              className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-[var(--muted)]/10"
            >
              <div className="min-w-0">
                <div className="font-medium">学员 #{t.user_id}</div>
                <div className="truncate text-sm text-[var(--muted)]">
                  {t.last_message_at
                    ? new Date(t.last_message_at * 1000).toLocaleString()
                    : '无消息'}
                </div>
              </div>
            </Link>
          </li>
        ))}
        {!items.length && <li className="px-4 py-8 text-center text-[var(--muted)]">暂无会话</li>}
      </ul>
    </div>
  )
}
