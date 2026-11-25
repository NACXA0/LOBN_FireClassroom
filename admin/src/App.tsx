import type { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from '@/components/Layout'
import { getToken } from '@/lib/api'
import { ActivityPage } from '@/pages/Activity'
import { BookingsPage } from '@/pages/Bookings'
import { CouponsPage } from '@/pages/Coupons'
import { LoginPage } from '@/pages/Login'
import { OpsPage } from '@/pages/Ops'
import { OrdersPage } from '@/pages/Orders'
import { OverviewPage } from '@/pages/Overview'
import { SettingsPage } from '@/pages/Settings'
import { UsersPage } from '@/pages/Users'
import { VouchersPage } from '@/pages/Vouchers'

function RequireAuth({ children }: { children: ReactNode }) {
  if (!getToken()) return <Navigate to="/login" replace />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<OverviewPage />} />
        <Route path="bookings" element={<BookingsPage />} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="rooms" element={<Navigate to="/" replace />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="coupons" element={<CouponsPage />} />
        <Route path="vouchers" element={<VouchersPage />} />
        <Route path="activity" element={<ActivityPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="ops" element={<OpsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
