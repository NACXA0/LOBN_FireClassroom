import { useEffect, useState, type ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from '@/components/Layout'
import { getToken } from '@/lib/api'
import { fetchStaffMe, isPlatformConsole, isTeacherConsole, type StaffMe } from '@/lib/staff'
import { StoreProvider, useStore } from '@/lib/storeContext'
import { ActivityPage } from '@/pages/Activity'
import { BookingsPage } from '@/pages/Bookings'
import { CampaignsPage } from '@/pages/Campaigns'
import { CourseSessionsPage } from '@/pages/CourseSessions'
import { LoginPage } from '@/pages/Login'
import { OpsPage } from '@/pages/Ops'
import { OrdersPage } from '@/pages/Orders'
import { OverviewPage } from '@/pages/Overview'
import { SessionsPage } from '@/pages/Sessions'
import { SettingsPage } from '@/pages/Settings'
import { StoreChatsPage, StoreChatDetailPage } from '@/pages/StoreChats'
import { TeachersPage } from '@/pages/Teachers'
import { UsersPage } from '@/pages/Users'
import { LearnPage } from '@/pages/Learn'
import { InvoicesPage } from '@/pages/Invoices'
import { ProductOrdersPage } from '@/pages/ProductOrders'
import { ProductsPage } from '@/pages/Products'
import { StaffPage } from '@/pages/Staff'
import { StaffDetailPage } from '@/pages/StaffDetail'
import { StoreDetailPage } from '@/pages/StoreDetail'
import { StoreProfilePage } from '@/pages/StoreProfile'
import { StoresPage } from '@/pages/Stores'
import { TeacherDetailPage } from '@/pages/TeacherDetail'
import { UserDetailPage } from '@/pages/UserDetail'
import { TeacherHomePage } from '@/pages/teacher/TeacherHome'
import { TeacherSchedulePage } from '@/pages/teacher/TeacherSchedule'
import { TeacherCoursesPage } from '@/pages/teacher/TeacherCourses'
import { TeacherHandoutsPage } from '@/pages/teacher/TeacherHandouts'
import { TeacherChatsPage } from '@/pages/teacher/TeacherChats'
import { TeacherChatDetailPage } from '@/pages/teacher/TeacherChatDetail'
import { TeacherStoresPage } from '@/pages/teacher/TeacherStores'
import { TeacherProfilePage } from '@/pages/teacher/TeacherProfile'

function RequireAuth({ children }: { children: ReactNode }) {
  if (!getToken()) return <Navigate to="/login" replace />
  return children
}

function useGateMe(): StaffMe | null | undefined {
  const { me, loading } = useStore()
  const [fallback, setFallback] = useState<StaffMe | null | undefined>(undefined)

  useEffect(() => {
    if (me || loading) return
    let cancelled = false
    fetchStaffMe()
      .then((m) => {
        if (!cancelled) setFallback(m)
      })
      .catch(() => {
        if (!cancelled) setFallback(null)
      })
    return () => {
      cancelled = true
    }
  }, [me, loading])

  if (me) return me
  if (loading) return undefined
  return fallback
}

function canStoreOps(m: StaffMe) {
  return !!m.can_store_ops
}

function canPlatform(m: StaffMe) {
  return isPlatformConsole(m)
}

function canStaffPage(m: StaffMe) {
  return !!(m.legacy || m.can_manage_staff || m.can_assign_manager || m.can_assign_ops)
}

function canTeacher(m: StaffMe) {
  return isTeacherConsole(m)
}

function Gate({
  allow,
  children,
}: {
  allow: (m: StaffMe) => boolean
  children: ReactNode
}) {
  const me = useGateMe()
  if (me === undefined) return <p className="text-[var(--muted)]">加载中…</p>
  if (!me || !allow(me)) return <Navigate to="/" replace />
  return children
}

function HomeRedirect() {
  const me = useGateMe()
  if (me === undefined) return <p className="text-[var(--muted)]">加载中…</p>
  if (me && isTeacherConsole(me)) return <Navigate to="/teacher" replace />
  return <OverviewPage />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <RequireAuth>
            <StoreProvider>
              <Layout />
            </StoreProvider>
          </RequireAuth>
        }
      >
        <Route index element={<HomeRedirect />} />
        <Route path="teacher" element={<Gate allow={canTeacher}><TeacherHomePage /></Gate>} />
        <Route path="teacher/schedule" element={<Gate allow={canTeacher}><TeacherSchedulePage /></Gate>} />
        <Route path="teacher/courses" element={<Gate allow={canTeacher}><TeacherCoursesPage /></Gate>} />
        <Route path="teacher/handouts" element={<Gate allow={canTeacher}><TeacherHandoutsPage /></Gate>} />
        <Route path="teacher/chats" element={<Gate allow={canTeacher}><TeacherChatsPage /></Gate>} />
        <Route path="teacher/chats/:id" element={<Gate allow={canTeacher}><TeacherChatDetailPage /></Gate>} />
        <Route path="teacher/stores" element={<Gate allow={canTeacher}><TeacherStoresPage /></Gate>} />
        <Route path="teacher/profile" element={<Gate allow={canTeacher}><TeacherProfilePage /></Gate>} />
        <Route path="courses" element={<Gate allow={canStoreOps}><CourseSessionsPage /></Gate>} />
        <Route path="chats" element={<Gate allow={canStoreOps}><StoreChatsPage /></Gate>} />
        <Route path="chats/:id" element={<Gate allow={canStoreOps}><StoreChatDetailPage /></Gate>} />
        <Route path="bookings" element={<Gate allow={canStoreOps}><BookingsPage /></Gate>} />
        <Route path="orders" element={<Gate allow={canStoreOps}><OrdersPage /></Gate>} />
        <Route path="product-orders" element={<Gate allow={canStoreOps}><ProductOrdersPage /></Gate>} />
        <Route path="invoices" element={<Gate allow={canStoreOps}><InvoicesPage /></Gate>} />
        <Route path="store" element={<Gate allow={canStoreOps}><StoreProfilePage /></Gate>} />
        <Route path="users" element={<Gate allow={canStoreOps}><UsersPage /></Gate>} />
        <Route path="users/:id" element={<Gate allow={canStoreOps}><UserDetailPage /></Gate>} />
        <Route path="teachers" element={<Gate allow={canStoreOps}><TeachersPage /></Gate>} />
        <Route path="teachers/:id" element={<Gate allow={canStoreOps}><TeacherDetailPage /></Gate>} />
        <Route path="campaigns" element={<Gate allow={canStoreOps}><CampaignsPage /></Gate>} />
        <Route path="coupons" element={<Navigate to="/campaigns" replace />} />
        <Route path="products" element={<Gate allow={canStoreOps}><ProductsPage /></Gate>} />
        <Route path="stores" element={<Gate allow={canPlatform}><StoresPage /></Gate>} />
        <Route path="stores/:id" element={<Gate allow={canPlatform}><StoreDetailPage /></Gate>} />
        <Route path="staff" element={<Gate allow={canStaffPage}><StaffPage /></Gate>} />
        <Route path="staff/:id" element={<Gate allow={canStaffPage}><StaffDetailPage /></Gate>} />
        <Route path="learn" element={<Gate allow={canStoreOps}><LearnPage /></Gate>} />
        <Route path="vouchers" element={<Navigate to="/campaigns" replace />} />
        <Route path="activity" element={<Gate allow={canStoreOps}><ActivityPage /></Gate>} />
        <Route path="settings" element={<Gate allow={canPlatform}><SettingsPage /></Gate>} />
        <Route
          path="sessions"
          element={
            <Gate allow={(m) => isPlatformConsole(m) || !!m.can_ops}>
              <SessionsPage />
            </Gate>
          }
        />
        <Route
          path="ops"
          element={
            <Gate allow={(m) => isPlatformConsole(m) || !!m.can_ops}>
              <OpsPage />
            </Gate>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
