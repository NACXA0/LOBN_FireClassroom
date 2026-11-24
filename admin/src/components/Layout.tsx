import {
  CalendarDays,
  LayoutDashboard,
  LogOut,
  Settings,
  Ticket,
  Users,
  WalletCards,
  Wrench,
} from 'lucide-react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { clearToken } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Button } from './ui'

const nav = [
  { to: '/', label: '概览', icon: LayoutDashboard },
  { to: '/bookings', label: '预约', icon: CalendarDays },
  { to: '/users', label: '学员', icon: Users },
  { to: '/coupons', label: '优惠券', icon: Ticket },
  { to: '/vouchers', label: '自建券', icon: WalletCards },
  { to: '/settings', label: '系统设置', icon: Settings },
  { to: '/ops', label: '运维', icon: Wrench },
]

export function Layout() {
  const navigate = useNavigate()
  return (
    <div className="flex min-h-screen">
      <aside className="flex w-56 flex-col bg-[var(--sidebar)] text-[var(--sidebar-fg)]">
        <div className="border-b border-white/10 px-4 py-5">
          <div className="text-sm text-slate-400">消防教室</div>
          <div className="text-lg font-semibold">管理后台</div>
        </div>
        <nav className="flex-1 space-y-1 p-3">
          {nav.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-white/10',
                  isActive && 'bg-white/15 text-white',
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
            className="w-full justify-start text-slate-300 hover:bg-white/10 hover:text-white"
            onClick={() => {
              clearToken()
              navigate('/login')
            }}
          >
            <LogOut size={16} />
            退出
          </Button>
        </div>
      </aside>
      <main className="flex-1 p-6">
        <Outlet />
      </main>
    </div>
  )
}
