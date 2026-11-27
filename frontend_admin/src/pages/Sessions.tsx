import { useEffect, useState } from 'react'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { TableCard, TableEmpty, Toolbar } from '@/components/DataTable'
import { Button, PageHeader } from '@/components/ui'
import { api } from '@/lib/api'
import { formatStaffActor, roleLabel } from '@/lib/labels'
import { fmtTime } from '@/lib/utils'

type SessionRow = {
  jti: string
  account_id: number | null
  actor: string
  role_key: string
  created_at: number
  expires_at: number
  revoked: boolean
  user_agent: string
  ip: string
  last_seen_at: number
  is_self?: boolean
}

export function SessionsPage() {
  const [items, setItems] = useState<SessionRow[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [q, setQ] = useState('')
  const [revokeJti, setRevokeJti] = useState<string | null>(null)
  const [revokeOthers, setRevokeOthers] = useState(false)
  const [busy, setBusy] = useState(false)

  async function load() {
    setLoading(true)
    setError('')
    try {
      const d = await api<{ items: SessionRow[] }>('/api/admin/sessions')
      setItems(d.items || [])
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const filtered = items.filter((s) => {
    const needle = q.trim().toLowerCase()
    if (!needle) return true
    const label = formatStaffActor(s.actor).toLowerCase()
    const role = roleLabel(s.role_key).toLowerCase()
    return (
      label.includes(needle) ||
      role.includes(needle) ||
      s.actor.toLowerCase().includes(needle) ||
      s.role_key.includes(needle) ||
      s.ip.includes(needle)
    )
  })

  async function doRevoke() {
    setBusy(true)
    try {
      if (revokeOthers) {
        await api('/api/admin/sessions/revoke-others', { method: 'POST' })
      } else if (revokeJti) {
        await api(`/api/admin/sessions/${revokeJti}/revoke`, { method: 'POST' })
      }
      setRevokeJti(null)
      setRevokeOthers(false)
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : '撤销失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="会话管理"
        actions={
          <Button variant="outline" onClick={() => setRevokeOthers(true)}>
            踢掉其他会话
          </Button>
        }
      />
      <Toolbar q={q} onQ={setQ} placeholder="身份 / IP" onRefresh={() => void load()} refreshing={loading} />
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
      <TableCard
        headers={
          <>
            <th className="px-2 py-2">账号</th>
            <th className="px-2 py-2">角色</th>
            <th className="px-2 py-2">IP</th>
            <th className="px-2 py-2">最近活跃</th>
            <th className="px-2 py-2">过期</th>
            <th className="px-2 py-2">状态</th>
            <th className="px-2 py-2">操作</th>
          </>
        }
      >
        {filtered.length === 0 ? (
          <TableEmpty colSpan={7} loading={loading} empty="暂无会话" />
        ) : (
          filtered.map((s) => (
            <tr key={s.jti} className="border-b border-slate-100">
              <td className="px-2 py-2 text-sm">
                {formatStaffActor(s.actor)}
                {s.is_self ? <span className="ml-2 text-xs text-[var(--primary)]">当前</span> : null}
              </td>
              <td className="px-2 py-2 text-sm">{roleLabel(s.role_key)}</td>
              <td className="px-2 py-2 font-mono text-xs">{s.ip || '—'}</td>
              <td className="px-2 py-2 text-xs text-[var(--muted)]">{fmtTime(s.last_seen_at)}</td>
              <td className="px-2 py-2 text-xs text-[var(--muted)]">{fmtTime(s.expires_at)}</td>
              <td className="px-2 py-2 text-sm">{s.revoked ? '已撤销' : '有效'}</td>
              <td className="px-2 py-2">
                {!s.revoked && !s.is_self ? (
                  <Button variant="outline" onClick={() => setRevokeJti(s.jti)}>
                    撤销
                  </Button>
                ) : (
                  <span className="text-xs text-[var(--muted)]">—</span>
                )}
              </td>
            </tr>
          ))
        )}
      </TableCard>

      <ConfirmDialog
        open={revokeJti != null || revokeOthers}
        onOpenChange={(v) => {
          if (!v) {
            setRevokeJti(null)
            setRevokeOthers(false)
          }
        }}
        title={revokeOthers ? '踢掉其他会话' : '撤销会话'}
        description={
          revokeOthers
            ? '将使本账号除当前以外的所有会话立即失效。请输入「确认」继续。'
            : '撤销后该设备需重新登录。请输入「确认」继续。'
        }
        busy={busy}
        onConfirm={doRevoke}
      />
    </div>
  )
}
