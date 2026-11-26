import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, setActiveStoreId, setToken } from '@/lib/api'
import { clearStaffMe } from '@/lib/staff'
import { Button, FieldLabel, Input } from '@/components/ui'

type DevPersona = { key: string; phone: string; label: string; hint?: string }

type AuthMode = {
  is_prod: boolean
  wx_login?: boolean
  password_login?: boolean
  admin_console_enabled?: boolean
  within?: Record<string, boolean>
  windows?: Record<string, { weekdays?: number[]; hour_start?: number; hour_end?: number }>
  timezone?: string
  dev_personas?: DevPersona[]
}

export function LoginPage() {
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState<AuthMode>({ is_prod: true, wx_login: true, password_login: false })
  const [ticketId, setTicketId] = useState('')
  const [ticketHint, setTicketHint] = useState('正在生成登录码…')
  const [blocked, setBlocked] = useState('')

  useEffect(() => {
    let cancelled = false
    let timer: number | undefined
    ;(async () => {
      try {
        const m = await api<AuthMode>('/api/admin/auth-mode')
        if (cancelled) return
        setMode(m)
        if (m.admin_console_enabled === false) {
          setBlocked('管理端已关闭，请联系运维在 START.sh 中开启')
          return
        }
        const anyOpen = Object.values(m.within || {}).some(Boolean)
        if (m.within && !anyOpen) {
          const w = m.windows?.admin
          setBlocked(
            `当前不在开启时段（默认周${(w?.weekdays || []).join('')} ${w?.hour_start ?? 4}–${w?.hour_end ?? 22}时，时区 ${m.timezone || ''}）`,
          )
          return
        }
        if (m.wx_login !== false) {
          const t = await api<{ ticket_id: string; expires_at: number }>('/api/admin/login-ticket', {
            method: 'POST',
          })
          if (cancelled) return
          setTicketId(t.ticket_id)
          setTicketHint('请用小程序打开「店员登录」，输入下方登录码完成验证')
          timer = window.setInterval(async () => {
            try {
              const polled = await api<{ status: string; access_token?: string }>(
                `/api/admin/login-ticket/${t.ticket_id}`,
              )
              if (polled.status === 'done' && polled.access_token) {
                setToken(polled.access_token)
                setActiveStoreId(null)
                clearStaffMe()
                navigate('/')
              }
            } catch {
              /* ignore poll errors */
            }
          }, 2000)
        }
      } catch (e) {
        if (!cancelled) {
          setMode({ is_prod: true, wx_login: true, password_login: true })
          setError(e instanceof Error ? e.message : '无法连接服务')
        }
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
      setActiveStoreId(null)
      clearStaffMe()
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : '登录失败')
    } finally {
      setBusy(false)
    }
  }

  const showPassword = mode.password_login !== false && !blocked

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden p-4">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_20%_20%,#b9d5ca_0%,transparent_50%),radial-gradient(ellipse_at_80%_0%,#efd5c0_0%,transparent_40%),linear-gradient(160deg,#10231c_0%,#1a3d32_45%,#243f36_100%)]" />
      <div className="relative w-full max-w-md animate-rise overflow-hidden rounded-3xl border border-white/15 bg-white/95 p-8 shadow-2xl backdrop-blur">
        <div className="mb-6">
          <div className="text-xs uppercase tracking-[0.25em] text-[var(--muted)]">LOBN Smart Office</div>
          <h1 className="mt-2 text-4xl text-[var(--text)]">消防教室</h1>
          <p className="mt-2 text-sm text-[var(--muted)]">店员管理入口</p>
        </div>

        {blocked ? (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
            {blocked}
          </div>
        ) : null}

        {!blocked && mode.wx_login !== false ? (
          <div className="mb-6 space-y-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="text-sm font-medium">微信扫码登录</div>
            <p className="text-xs text-[var(--muted)]">{ticketHint}</p>
            {ticketId ? (
              <div className="rounded-xl bg-black/5 px-3 py-3 font-mono text-lg tracking-widest">{ticketId}</div>
            ) : null}
          </div>
        ) : null}

        {showPassword ? (
          <form className="space-y-4" onSubmit={(e) => void onSubmit(e)}>
            {!mode.is_prod && mode.dev_personas?.length ? (
              <div className="space-y-2">
                <div className="text-xs text-[var(--muted)]">示例账号（三角色）</div>
                <div className="grid grid-cols-3 gap-2">
                  {mode.dev_personas.map((p) => (
                    <button
                      key={p.key}
                      type="button"
                      title={p.hint || p.phone}
                      disabled={busy}
                      onClick={() => {
                        setUsername(p.key)
                        setPassword('')
                        void (async () => {
                          setBusy(true)
                          setError('')
                          try {
                            const data = await api<{ access_token: string }>('/api/admin/login', {
                              method: 'POST',
                              body: JSON.stringify({ username: p.key, password: '' }),
                            })
                            setToken(data.access_token)
                            setActiveStoreId(null)
                            clearStaffMe()
                            navigate('/')
                          } catch (err) {
                            setError(err instanceof Error ? err.message : '登录失败')
                          } finally {
                            setBusy(false)
                          }
                        })()
                      }}
                      className="rounded-xl border border-[var(--border)] bg-[var(--surface)] px-2 py-2.5 text-center text-sm transition hover:border-[var(--primary)]/40 hover:bg-[var(--primary-soft)]/50"
                    >
                      <div className="font-medium">{p.label}</div>
                      <div className="mt-0.5 font-mono text-[10px] text-[var(--muted)]">{p.key}</div>
                    </button>
                  ))}
                </div>
              </div>
            ) : null}
            <div>
              <FieldLabel htmlFor="u">账号</FieldLabel>
              <Input id="u" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" />
            </div>
            <div>
              <FieldLabel htmlFor="p">口令</FieldLabel>
              <Input
                id="p"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                autoFocus
              />
            </div>
            {error ? <p className="text-sm text-[var(--danger)]">{error}</p> : null}
            <Button className="w-full py-2.5" disabled={busy} type="submit">
              {busy ? '登录中…' : '登录'}
            </Button>
          </form>
        ) : error ? (
          <p className="text-sm text-[var(--danger)]">{error}</p>
        ) : null}
      </div>
    </div>
  )
}
