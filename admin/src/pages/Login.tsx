import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, setToken } from '@/lib/api'
import { Button, FieldLabel, Input } from '@/components/ui'

export function LoginPage() {
  const navigate = useNavigate()
  const [username, setUsername] = useState('admin')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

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

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden p-4">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_20%_20%,#b9d5ca_0%,transparent_50%),radial-gradient(ellipse_at_80%_0%,#efd5c0_0%,transparent_40%),linear-gradient(160deg,#10231c_0%,#1a3d32_45%,#243f36_100%)]" />
      <div className="pointer-events-none absolute -left-20 top-24 h-64 w-64 rounded-full bg-[#c45c26]/20 blur-3xl animate-fade" />
      <div className="pointer-events-none absolute bottom-10 right-10 h-72 w-72 rounded-full bg-teal-300/10 blur-3xl" />

      <div className="relative w-full max-w-md animate-rise overflow-hidden rounded-3xl border border-white/15 bg-white/95 p-8 shadow-2xl backdrop-blur">
        <div className="mb-6">
          <div className="text-xs uppercase tracking-[0.25em] text-[var(--muted)]">LOBN Smart Office</div>
          <h1 className="mt-2 text-4xl text-[var(--text)]">消防教室</h1>
          <p className="mt-2 text-sm text-[var(--muted)]">店员管理入口 · 开门由内网总控执行</p>
        </div>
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
            {busy ? '登录中…' : '进入后台'}
          </Button>
        </form>
      </div>
    </div>
  )
}
