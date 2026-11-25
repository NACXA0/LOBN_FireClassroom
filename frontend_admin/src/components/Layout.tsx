import {
  CalendarDays,
  ClipboardList,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  MapPin,
  ScrollText,
  Settings,
  Ticket,
  UserCog,
  Users,
  WalletCards,
  Wrench,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { clearToken } from '@/lib/api'
import { clearStaffMe, fetchStaffMe, type StaffMe } from '@/lib/staff'
import { cn } from '@/lib/utils'
import { Button } from './ui'

type NavItem = {
  to: string
  label: string
  icon: typeof LayoutDashboard
  show: (me: StaffMe) => boolean
}

const nav: NavItem[] = [
  { to: '/', label: '概览', icon: LayoutDashboard, show: () => true },
  { to: '/bookings', label: '预约', icon: CalendarDays, show: (m) => m.legacy || !m.is_admin },
  { to: '/orders', label: '订单营业', icon: ClipboardList, show: (m) => m.legacy || !m.is_admin },
  { to: '/users', label: '学员', icon: Users, show: () => true },
  { to: '/teachers', label: '老师', icon: GraduationCap, show: (m) => m.legacy || !m.is_admin },
  {
    to: '/products',
    label: '商品',
    icon: WalletCards,
    show: (m) => m.legacy || m.can_edit_price || !m.is_admin,
  },
  { to: '/stores', label: '门店', icon: MapPin, show: (m) => m.legacy || m.can_manage_stores },
  { to: '/staff', label: '店员角色', icon: UserCog, show: (m) => m.legacy || m.can_manage_staff },
  { to: '/learn', label: '学习', icon: GraduationCap, show: () => true },
  { to: '/coupons', label: '优惠券', icon: Ticket, show: (m) => m.legacy || !m.is_admin },
  { to: '/vouchers', label: '自建券', icon: Ticket, show: (m) => m.legacy || !m.is_admin },
  { to: '/activity', label: '通知日志', icon: ScrollText, show: () => true },
  { to: '/settings', label: '系统设置', icon: Settings, show: (m) => m.legacy || m.is_admin },
  { to: '/ops', label: '运维', icon: Wrench, show: (m) => m.legacy || m.can_ops },
]

export function Layout() {
  const navigate = useNavigate()
  const [me, setMe] = useState<StaffMe | null>(null)

  useEffect(() => {
    void fetchStaffMe()
      .then(setMe)
      .catch(() => setMe(null))
  }, [])

  const items = me ? nav.filter((n) => n.show(me)) : nav

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-60 flex-col border-r border-white/5 bg-[var(--sidebar)] text-[var(--sidebar-fg)]">
        <div className="border-b border-white/10 px-5 py-6">
          <div className="text-xs uppercase tracking-[0.2em] text-[var(--sidebar-muted)]">LOBN</div>
          <div
            className="mt-1 font-[family-name:var(--font-display)] text-2xl leading-tight text-white"
            style={{ fontFamily: 'Instrument Serif, serif' }}
          >
            消防教室
          </div>
          <div className="mt-1 text-xs text-[var(--sidebar-muted)]">
            {me
              ? `${me.staff_role || me.role}${me.phone ? ` · ${me.phone}` : ''}`
              : '预约 · 门禁 · 运营'}
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto p-3">
          {items.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                cn(
                  'nav-link flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm text-[var(--sidebar-muted)]',
                  isActive && 'bg-white/10 text-white shadow-inner',
                )
              }
            >
              <Icon size={16} />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="p-3">
          <Button
            variant="ghost"
            className="w-full justify-start text-[var(--sidebar-muted)] hover:bg-white/10 hover:text-white"
            onClick={() => {
              clearToken()
              clearStaffMe()
              navigate('/login')
            }}
          >
            <LogOut size={16} />
            退出
          </Button>
        </div>
      </aside>
      <main className="flex-1 overflow-x-hidden p-6 md:p-8">
        <Outlet />
      </main>
    </div>
  )
}
