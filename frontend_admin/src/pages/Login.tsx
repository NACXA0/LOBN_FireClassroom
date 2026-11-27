import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { api, setActiveStoreId, setAsConsole, setToken } from '@/lib/api'
import { clearStaffMe } from '@/lib/staff'
import { cn } from '@/lib/utils'

type AuthMode = {
  admin_console_enabled?: boolean
  within?: Record<string, boolean>
}

type Ticket = {
  ticket_id: string
  expires_at: number
  qr_png_base64?: string
  qr_error?: string
}

/** 登录页对外文案：不暴露配置 / 环境细节 */
const QR_FAIL_HINT = '暂时无法生成登录码，请稍后重试'

export function LoginPage() {
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [blocked, setBlocked] = useState('')
  const [ticket, setTicket] = useState<Ticket | null>(null)
  const [loadingQr, setLoadingQr] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [now, setNow] = useState(() => Date.now() / 1000)
  const pollRef = useRef<number | undefined>(undefined)
  const clockRef = useRef<number | undefined>(undefined)

  const enterWithToken = useCallback(
    (accessToken: string) => {
      setToken(accessToken)
      setActiveStoreId(null)
      setAsConsole(null)
      clearStaffMe()
      navigate('/')
    },
    [navigate],
  )

  const clearPoll = useCallback(() => {
    if (pollRef.current) {
      window.clearInterval(pollRef.current)
      pollRef.current = undefined
    }
  }, [])

  const startPoll = useCallback(
    (ticketId: string) => {
      clearPoll()
      pollRef.current = window.setInterval(async () => {
        try {
          const polled = await api<{ status: string; access_token?: string }>(
            `/api/admin/login-ticket/${ticketId}`,
          )
          if (polled.status === 'done' && polled.access_token) {
            clearPoll()
            enterWithToken(polled.access_token)
          }
          if (polled.status === 'expired') clearPoll()
        } catch {
          /* ignore */
        }
      }, 2000)
    },
    [clearPoll, enterWithToken],
  )

  const issueTicket = useCallback(async () => {
    setRefreshing(true)
    setError('')
    clearPoll()
    try {
      const t = await api<Ticket>('/api/admin/login-ticket', { method: 'POST' })
      setTicket(t)
      setNow(Date.now() / 1000)
      if (t.qr_png_base64) {
        setError('')
        startPoll(t.ticket_id)
      } else {
        setError(QR_FAIL_HINT)
      }
    } catch {
      setTicket(null)
      setError(QR_FAIL_HINT)
    } finally {
      setLoadingQr(false)
      setRefreshing(false)
    }
  }, [clearPoll, startPoll])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const m = await api<AuthMode>('/api/admin/auth-mode')
        if (cancelled) return
        if (m.admin_console_enabled === false) {
          setBlocked('管理端已关闭')
          setLoadingQr(false)
          return
        }
        const anyOpen = Object.values(m.within || {}).some(Boolean)
        if (m.within && !anyOpen) {
          setBlocked('当前不在服务时段')
          setLoadingQr(false)
          return
        }
        await issueTicket()
      } catch {
        if (!cancelled) {
          setError('无法连接服务，请稍后重试')
          setLoadingQr(false)
        }
      }
    })()
    clockRef.current = window.setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => {
      cancelled = true
      clearPoll()
      if (clockRef.current) window.clearInterval(clockRef.current)
    }
  }, [clearPoll, issueTicket])

  const remain = ticket ? Math.max(0, Math.floor(ticket.expires_at - now)) : 0
  const expired = !!ticket && remain <= 0
  const showQr = !!(ticket?.qr_png_base64)
  const canRefresh = expired || (!loadingQr && !refreshing && (!showQr || !!error))

  useEffect(() => {
    if (expired) clearPoll()
  }, [expired, clearPoll])

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden p-4">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_20%_20%,#b9d5ca_0%,transparent_50%),radial-gradient(ellipse_at_80%_0%,#efd5c0_0%,transparent_40%),linear-gradient(160deg,#10231c_0%,#1a3d32_45%,#243f36_100%)]" />
      <div className="relative w-full max-w-sm animate-rise overflow-hidden rounded-3xl border border-white/15 bg-white/95 p-8 shadow-2xl backdrop-blur">
        <div className="mb-8 text-center">
          <div className="text-xs uppercase tracking-[0.25em] text-[var(--muted)]">LOBN</div>
          <h1 className="mt-2 text-3xl text-[var(--text)]">消防教室</h1>
        </div>

        {blocked ? (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-center text-sm text-amber-950">
            {blocked}
          </div>
        ) : (
          <div className="flex flex-col items-center gap-5">
            <div className="relative h-[280px] w-[280px] overflow-hidden rounded-2xl border border-[var(--border)] bg-white p-3">
              {loadingQr || refreshing ? (
                <div className="flex h-full items-center justify-center text-sm text-[var(--muted)]">加载中…</div>
              ) : showQr ? (
                <img
                  src={`data:image/png;base64,${ticket!.qr_png_base64}`}
                  alt=""
                  className={cn('h-full w-full object-contain', expired && 'blur-[1px]')}
                />
              ) : null}

              {canRefresh || expired ? (
                <button
                  type="button"
                  onClick={() => void issueTicket()}
                  disabled={refreshing}
                  className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/55 text-white outline-none"
                >
                  <RefreshCw size={36} strokeWidth={2} className={cn(refreshing && 'animate-spin')} />
                  <span className="text-sm font-medium">点击刷新</span>
                </button>
              ) : null}
            </div>

            <p className="text-sm text-[var(--muted)]">微信扫码登录</p>
            {error && !expired ? <p className="text-center text-sm text-[var(--danger)]">{error}</p> : null}
          </div>
        )}
      </div>
    </div>
  )
}
