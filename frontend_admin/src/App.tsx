import { useEffect, useState, type ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from '@/components/Layout'
import { api, getToken, setToken } from '@/lib/api'
import { ActivityPage } from '@/pages/Activity'
import { BookingsPage } from '@/pages/Bookings'
import { CouponsPage } from '@/pages/Coupons'
import { LoginPage } from '@/pages/Login'
import { OpsPage } from '@/pages/Ops'
import { OrdersPage } from '@/pages/Orders'
import { OverviewPage } from '@/pages/Overview'
import { SettingsPage } from '@/pages/Settings'
import { TeachersPage } from '@/pages/Teachers'
import { UsersPage } from '@/pages/Users'
import { LearnPage } from '@/pages/Learn'
import { ProductsPage } from '@/pages/Products'
import { StaffPage } from '@/pages/Staff'
import { StoresPage } from '@/pages/Stores'
import { VouchersPage } from '@/pages/Vouchers'

function RequireAuth({ children, isProd }: { children: ReactNode; isProd: boolean }) {
  if (!isProd) return children
  if (!getToken()) return <Navigate to="/login" replace />
  return children
}

export default function App() {
  const [ready, setReady] = useState(false)
  const [isProd, setIsProd] = useState(true)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const mode = await api<{ is_prod: boolean }>('/api/admin/auth-mode')
        if (cancelled) return
        setIsProd(!!mode.is_prod)
        if (!mode.is_prod && !getToken()) {
          // 非生产：自动拿一枚店员令牌，避免前端仍卡在登录页
          const data = await api<{ access_token: string }>('/api/admin/login', {
            method: 'POST',
            body: JSON.stringify({ username: 'admin', password: '' }),
          })
          if (!cancelled) setToken(data.access_token)
        }
      } catch {
        if (!cancelled) setIsProd(true)
      } finally {
        if (!cancelled) setReady(true)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  if (!ready) {
    return <p className="p-8 text-[var(--muted)]">加载中…</p>
  }

  return (
    <Routes>
      <Route path="/login" element={isProd ? <LoginPage /> : <Navigate to="/" replace />} />
      <Route
        path="/"
        element={
          <RequireAuth isProd={isProd}>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<OverviewPage />} />
        <Route path="bookings" element={<BookingsPage />} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="rooms" element={<Navigate to="/" replace />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="teachers" element={<TeachersPage />} />
        <Route path="coupons" element={<CouponsPage />} />
        <Route path="products" element={<ProductsPage />} />
        <Route path="stores" element={<StoresPage />} />
        <Route path="staff" element={<StaffPage />} />
        <Route path="learn" element={<LearnPage />} />
        <Route path="vouchers" element={<VouchersPage />} />
        <Route path="activity" element={<ActivityPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="ops" element={<OpsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
