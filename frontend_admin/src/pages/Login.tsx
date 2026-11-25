import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, setToken } from '@/lib/api'
import { Button, FieldLabel, Input } from '@/components/ui'

type AuthMode = {
  is_prod: boolean
  wx_login?: boolean
  password_login?: boolean
}

export function LoginPage() {
  const navigate = useNavigate()
  const [username, setUsername] = useState('admin')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState<AuthMode>({ is_prod: true, wx_login: true, password_login: false })
  const [ticketId, setTicketId] = useState('')
  const [ticketHint, setTicketHint] = useState('正在生成登录码…')

  useEffect(() => {
    let cancelled = false
    let timer: number | undefined
    ;(async () => {
      try {
        const m = await api<AuthMode>('/api/admin/auth-mode')
        if (cancelled) return
        setMode(m)
        if (m.wx_login !== false) {
          const t = await api<{ ticket_id: string; expires_at: number }>('/api/admin/login-ticket', {
            method: 'POST',
          })
          if (cancelled) return
          setTicketId(t.ticket_id)
          setTicketHint('请用小程序扫码或打开「店员登录」页，输入下方登录码')
          timer = window.setInterval(async () => {
            try {
              const polled = await api<{ status: string; access_token?: string }>(
                `/api/admin/login-ticket/${t.ticket_id}`,
              )
              if (polled.status === 'done' && polled.access_token) {
                setToken(polled.access_token)
                navigate('/')
              }
            } catch {
              /* ignore poll errors */
            }
          }, 2000)
        }
      } catch {
        if (!cancelled) setMode({ is_prod: true, wx_login: true, password_login: true })
      }
    })()
    return () => {
      cancelled = true
      if (timer) window.clearInterval(timer)
    }
  }, [navigate])

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = await api<{ access_token: string }>('/api/admin/login', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      })
      setToken(data.access_token)
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : '登录失败')
    } finally {
      setBusy(false)
    }
  }

  const showPassword = mode.password_login !== false

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden p-4">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_20%_20%,#b9d5ca_0%,transparent_50%),radial-gradient(ellipse_at_80%_0%,#efd5c0_0%,transparent_40%),linear-gradient(160deg,#10231c_0%,#1a3d32_45%,#243f36_100%)]" />
      <div className="relative w-full max-w-md animate-rise overflow-hidden rounded-3xl border border-white/15 bg-white/95 p-8 shadow-2xl backdrop-blur">
        <div className="mb-6">
          <div className="text-xs uppercase tracking-[0.25em] text-[var(--muted)]">LOBN Smart Office</div>
          <h1 className="mt-2 text-4xl text-[var(--text)]">消防教室</h1>
          <p className="mt-2 text-sm text-[var(--muted)]">店员管理入口 · 按店角色登录</p>
        </div>

        {mode.wx_login !== false ? (
          <div className="mb-6 space-y-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="text-sm font-medium">微信扫码登录</div>
            <p className="text-xs text-[var(--muted)]">{ticketHint}</p>
            {ticketId ? (
              <div className="rounded-xl bg-black/5 px-3 py-3 font-mono text-lg tracking-widest">{ticketId}</div>
            ) : null}
            <p className="text-xs text-[var(--muted)]">
              小程序路径：packageUser/staffLogin/staffLogin。已绑定微信直接进；首次需授权手机号。
            </p>
          </div>
        ) : null}

        {showPassword ? (
          <form className="space-y-4" onSubmit={onSubmit}>
            <div>
              <FieldLabel htmlFor="u">用户名</FieldLabel>
              <Input id="u" value={username} onChange={(e) => setUsername(e.target.value)} />
            </div>
            <div>
              <FieldLabel htmlFor="p">口令</FieldLabel>
              <Input
                id="p"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoFocus
              />
            </div>
            {error ? <p className="text-sm text-[var(--danger)]">{error}</p> : null}
            <Button className="w-full py-2.5" disabled={busy} type="submit">
              {busy ? '登录中…' : '口令进入'}
            </Button>
          </form>
        ) : error ? (
          <p className="text-sm text-[var(--danger)]">{error}</p>
        ) : null}
      </div>
    </div>
  )
}
