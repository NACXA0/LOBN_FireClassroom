import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import {
  BookOpen,
  CalendarDays,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock3,
  FileText,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  MapPin,
  MessageSquare,
  Package,
  PanelLeft,
  ScrollText,
  Settings,
  Shield,
  Store,
  Ticket,
  UserCog,
  Users,
  WalletCards,
  Wrench,
} from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { clearToken } from '@/lib/api'
import { clear as clearQueryCache } from '@/lib/query'
import { roleLabel, staffDisplayName } from '@/lib/labels'
import { clearStaffMe, isPlatformConsole, isTeacherConsole, type StaffMe } from '@/lib/staff'
import { canSelectStore, storeActingLabel, useStore } from '@/lib/storeContext'
import { cn } from '@/lib/utils'

type NavItem = {
  to: string
  label: string
  icon: typeof LayoutDashboard
  show: (me: StaffMe) => boolean
  labelFor?: (me: StaffMe) => string
}

type NavGroup = {
  label: string
  items: NavItem[]
}

/** 门店端：约课/学员等。平台端：门店开通/系统。教师：独立控制台。 */
const storeOps = (m: StaffMe) => !!m.can_store_ops && !isTeacherConsole(m)
const platform = (m: StaffMe) => isPlatformConsole(m)
const teacher = (m: StaffMe) => isTeacherConsole(m)
const notTeacher = (m: StaffMe) => !isTeacherConsole(m)

/** 管理员：门店开通、店长、系统。店长/运维：本店运营。教师：六个入口。 */
const nav: NavGroup[] = [
  {
    label: '工作台',
    items: [
      { to: '/teacher', label: '概览', icon: LayoutDashboard, show: teacher },
      { to: '/', label: '概览', icon: LayoutDashboard, show: notTeacher },
    ],
  },
  {
    label: '教学',
    items: [
      { to: '/teacher/schedule', label: '我的时间', icon: Clock3, show: teacher },
      { to: '/teacher/courses', label: '约课', icon: CalendarDays, show: teacher },
      { to: '/teacher/handouts', label: '课件', icon: BookOpen, show: teacher },
      { to: '/teacher/chats', label: '学员会话', icon: MessageSquare, show: teacher },
      { to: '/teacher/stores', label: '门店', icon: Store, show: teacher },
    ],
  },
  {
    label: '教室',
    items: [
      { to: '/courses', label: '约课', icon: CalendarDays, show: storeOps },
      { to: '/chats', label: '到店会话', icon: MessageSquare, show: storeOps },
      { to: '/bookings', label: '预约(旧)', icon: CalendarDays, show: storeOps },
      { to: '/store', label: '本店', icon: Store, show: storeOps },
    ],
  },
  {
    label: '人员',
    items: [
      { to: '/users', label: '学员', icon: Users, show: storeOps },
      { to: '/teachers', label: '老师', icon: GraduationCap, show: storeOps },
      {
        to: '/staff',
        label: '店员',
        icon: UserCog,
        show: (m) =>
          notTeacher(m) && !!(m.can_manage_staff || m.can_assign_manager || m.can_assign_ops),
        labelFor: (m) =>
          m.can_assign_manager && !m.can_assign_ops ? '店长' : '店员',
      },
    ],
  },
  {
    label: '营业',
    items: [
      { to: '/product-orders', label: '商品订单', icon: Package, show: storeOps },
      { to: '/invoices', label: '发票', icon: FileText, show: storeOps },
      { to: '/products', label: '商品', icon: WalletCards, show: storeOps },
      { to: '/campaigns', label: '活动', icon: Ticket, show: storeOps },
    ],
  },
  {
    label: '内容',
    items: [{ to: '/learn', label: '学习', icon: GraduationCap, show: storeOps }],
  },
  {
    label: '门店',
    items: [{ to: '/stores', label: '门店', icon: MapPin, show: platform }],
  },
  {
    label: '系统',
    items: [
      { to: '/activity', label: '通知日志', icon: ScrollText, show: storeOps },
      { to: '/settings', label: '系统设置', icon: Settings, show: platform },
      { to: '/ops', label: '系统运维', icon: Wrench, show: platform },
      {
        to: '/sessions',
        label: '会话',
        icon: Shield,
        show: platform,
      },
    ],
  },
]

const WIDTH_KEY = 'lobn_sidebar_width'
const COLLAPSED_KEY = 'lobn_sidebar_collapsed'
const MIN_W = 200
const MAX_W = 360
const DEFAULT_W = 240
const ICON_W = 72

function identityLabel(me: StaffMe, storeId: number | null) {
  if (isTeacherConsole(me) || isPlatformConsole(me) || storeId == null) {
    return staffDisplayName(me) || roleLabel(me.staff_role)
  }
  const storeRole = storeActingLabel(me, storeId)
  return storeRole || staffDisplayName(me)
}

function readWidth() {
  const n = Number(localStorage.getItem(WIDTH_KEY))
  if (!Number.isFinite(n)) return DEFAULT_W
  return Math.min(MAX_W, Math.max(MIN_W, n))
}

export function Layout() {
  const navigate = useNavigate()
  const { activeStoreId, setActiveStoreId, enterTeacherConsole, enterPlatformConsole, stores, me, loading } =
    useStore()
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSED_KEY) === '1')
  const [width, setWidth] = useState(readWidth)
  const dragging = useRef(false)

  const groups = me
    ? nav
        .map((group) => ({ ...group, items: group.items.filter((item) => item.show(me)) }))
        .filter((group) => group.items.length > 0)
    : []

  const current = activeStoreId != null ? stores.find((store) => store.id === activeStoreId) : undefined
  const role = me ? identityLabel(me, activeStoreId ?? null) : loading ? '加载中…' : ''
  const isPlatform = !!(me && isPlatformConsole(me))
  const isTeacher = !!(me && isTeacherConsole(me))
  const canReturnPlatform = !!(me && (me.is_admin || me.legacy))
  const canEnterTeacher = !!(me && me.is_teacher && me.teacher_id)
  const triggerTitle = me
    ? isTeacher
      ? '教师控制台'
      : isPlatform
        ? '平台管理员'
        : `${current?.name || '门店'} · ${role}`
    : loading
      ? '加载中…'
      : '未登录'
  const asideW = collapsed ? ICON_W : width
  /** 多身份可切换：平台 / 门店 / 教师；纯教师无其它身份则不下拉 */
  const canSwitchStore = !!(
    me &&
    (stores.length > 0 || canReturnPlatform || (canEnterTeacher && (canReturnPlatform || Object.keys(me.store_roles || {}).length > 0)))
  )

  function logout() {
    clearToken()
    clearStaffMe()
    clearQueryCache()
    navigate('/login')
  }

  function toggleCollapsed() {
    setCollapsed((v) => {
      const next = !v
      localStorage.setItem(COLLAPSED_KEY, next ? '1' : '0')
      return next
    })
  }

  const onMove = useCallback((e: MouseEvent) => {
    if (!dragging.current) return
    const next = Math.min(MAX_W, Math.max(MIN_W, e.clientX))
    setWidth(next)
  }, [])

  const onUp = useCallback(() => {
    if (!dragging.current) return
    dragging.current = false
    document.body.style.cursor = ''
    document.body.style.userSelect = ''
    setWidth((w) => {
      localStorage.setItem(WIDTH_KEY, String(w))
      return w
    })
  }, [])

  useEffect(() => {
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    return () => {
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
    }
  }, [onMove, onUp])

  return (
    <div className="flex min-h-screen">
      <aside
        style={{ width: asideW }}
        className="relative sticky top-0 flex h-screen shrink-0 flex-col border-r border-white/5 bg-[var(--sidebar)] text-[var(--sidebar-fg)] transition-[width] duration-200"
      >
        <div className={cn('border-b border-white/10', collapsed ? 'px-2 py-3' : 'px-3 py-4')}>
          <div className={cn('flex items-center', collapsed ? 'justify-center' : 'justify-between gap-2')}>
            {!collapsed ? (
              <div className="text-[10px] uppercase tracking-[0.22em] text-[var(--sidebar-muted)]">LOBN</div>
            ) : null}
            <button
              type="button"
              onClick={toggleCollapsed}
              className="rounded-md p-1.5 text-[var(--sidebar-muted)] outline-none hover:bg-white/10 hover:text-white"
              title={collapsed ? '展开侧栏' : '收起侧栏'}
              aria-label={collapsed ? '展开侧栏' : '收起侧栏'}
            >
              {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
            </button>
          </div>

          {canSwitchStore ? (
            <DropdownMenu.Root>
              <DropdownMenu.Trigger
                type="button"
                disabled={loading && !me}
                title={triggerTitle}
                className={cn(
                  'mt-2 flex w-full items-center rounded-lg text-left outline-none hover:bg-white/10 focus-visible:bg-white/10 disabled:opacity-60 data-[state=open]:bg-white/10',
                  isPlatform && 'border border-amber-400/25 bg-amber-500/10',
                  collapsed ? 'justify-center px-1 py-2' : 'gap-2 px-2 py-2',
                )}
              >
                {collapsed ? (
                  isPlatform ? (
                    <Shield size={18} className="text-amber-200" />
                  ) : isTeacher ? (
                    <GraduationCap size={18} className="text-white" />
                  ) : (
                    <PanelLeft size={18} className="text-white" />
                  )
                ) : (
                  <>
                    {isPlatform ? (
                      <Shield size={16} className="shrink-0 text-amber-200" />
                    ) : isTeacher ? (
                      <GraduationCap size={16} className="shrink-0 text-white" />
                    ) : (
                      <Store size={16} className="shrink-0 text-white" />
                    )}
                    <span className="min-w-0 flex-1">
                      <span
                        className={cn(
                          'block truncate text-sm font-medium',
                          isPlatform ? 'text-amber-50' : 'text-white',
                        )}
                      >
                        {isPlatform ? '平台管理员' : isTeacher ? '教师控制台' : current?.name || '门店'}
                      </span>
                      <span
                        className={cn(
                          'block truncate text-xs',
                          isPlatform ? 'text-amber-100/70' : 'text-[var(--sidebar-muted)]',
                        )}
                      >
                        {isPlatform ? '管理员端 · 无门店' : isTeacher ? '约课 · 课件 · 会话' : role}
                      </span>
                    </span>
                    <ChevronDown size={14} className="shrink-0 text-[var(--sidebar-muted)]" />
                  </>
                )}
              </DropdownMenu.Trigger>
              <DropdownMenu.Portal>
                <DropdownMenu.Content
                  align="start"
                  sideOffset={6}
                  className="z-50 max-h-80 min-w-[15rem] overflow-y-auto rounded-xl border border-[var(--border)] bg-white p-1 text-sm text-[var(--text)] shadow-xl"
                >
                  <div className="px-2.5 py-1.5 text-[11px] text-[var(--muted)]">切换控制台 / 门店</div>
                  {canReturnPlatform ? (
                    <DropdownMenu.Item
                      onSelect={() => {
                        enterPlatformConsole()
                        navigate('/')
                      }}
                      className={cn(
                        'flex cursor-pointer items-center justify-between gap-2 rounded-lg px-2.5 py-2 outline-none data-[highlighted]:bg-[var(--primary-soft)]',
                        isPlatform && 'text-[var(--primary)]',
                      )}
                    >
                      <span className="min-w-0 truncate font-medium">平台管理员</span>
                      {isPlatform ? <Check size={14} /> : null}
                    </DropdownMenu.Item>
                  ) : null}
                  {canEnterTeacher ? (
                    <DropdownMenu.Item
                      onSelect={() => {
                        enterTeacherConsole()
                        navigate('/teacher')
                      }}
                      className={cn(
                        'flex cursor-pointer items-center justify-between gap-2 rounded-lg px-2.5 py-2 outline-none data-[highlighted]:bg-[var(--primary-soft)]',
                        isTeacher && 'text-[var(--primary)]',
                      )}
                    >
                      <span className="min-w-0 truncate font-medium">教师控制台</span>
                      {isTeacher ? <Check size={14} /> : null}
                    </DropdownMenu.Item>
                  ) : null}
                  {stores.map((store) => {
                    const allowed = canSelectStore(me, store.id)
                    const selected = !isPlatform && !isTeacher && store.id === activeStoreId
                    const identity = me ? storeActingLabel(me, store.id) : ''
                    return (
                      <DropdownMenu.Item
                        key={store.id}
                        disabled={!allowed}
                        onSelect={() => {
                          if (allowed) {
                            setActiveStoreId(store.id)
                            navigate('/')
                          }
                        }}
                        className={cn(
                          'flex cursor-pointer items-center justify-between gap-2 rounded-lg px-2.5 py-2 outline-none data-[highlighted]:bg-[var(--primary-soft)] data-[disabled]:cursor-not-allowed data-[disabled]:opacity-40',
                          selected && 'text-[var(--primary)]',
                        )}
                      >
                        <span className="min-w-0 truncate font-medium">
                          {store.name}
                          {identity ? ` · ${identity}` : ''}
                        </span>
                        {selected ? <Check size={14} /> : null}
                      </DropdownMenu.Item>
                    )
                  })}
                  {!stores.length ? (
                    <div className="px-2.5 py-2 text-xs text-[var(--muted)]">暂无门店，请先在平台端开通</div>
                  ) : null}
                </DropdownMenu.Content>
              </DropdownMenu.Portal>
            </DropdownMenu.Root>
          ) : (
            <div
              className={cn(
                'mt-2 rounded-lg',
                isPlatform && 'border border-amber-400/25 bg-amber-500/10',
                collapsed ? 'flex justify-center px-1 py-2' : 'px-2 py-2',
              )}
              title={triggerTitle}
            >
              {collapsed ? (
                isPlatform ? (
                  <Shield size={18} className="text-amber-200" />
                ) : (
                  <Store size={18} className="text-white" />
                )
              ) : isTeacher ? (
                <div className="flex items-start gap-2">
                  <GraduationCap size={16} className="mt-0.5 shrink-0 text-white" />
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-white">教师控制台</div>
                    <div className="truncate text-[11px] text-[var(--sidebar-muted)]">约课 · 课件 · 会话</div>
                  </div>
                </div>
              ) : isPlatform ? (
                <div className="flex items-start gap-2">
                  <Shield size={16} className="mt-0.5 shrink-0 text-amber-200" />
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-amber-50">平台管理员</div>
                    <div className="truncate text-[11px] text-amber-100/70">管理员端 · 无门店</div>
                  </div>
                </div>
              ) : (
                <>
                  <div className="truncate text-sm font-medium text-white">门店</div>
                  <div className="truncate text-xs text-[var(--sidebar-muted)]">{role}</div>
                </>
              )}
            </div>
          )}
        </div>

        <nav className={cn('flex-1 overflow-y-auto', collapsed ? 'p-1.5' : 'p-3')}>
          {me
            ? groups.map((group, index) => (
                <div key={group.label} className={index === 0 ? '' : collapsed ? 'mt-1' : 'mt-2'}>
                  {!collapsed ? (
                    <div className="px-3 pt-2 pb-1 text-[11px] text-[var(--sidebar-muted)]">{group.label}</div>
                  ) : null}
                  <div className="space-y-0.5">
                    {group.items.map((item) => {
                      const label = (me && item.labelFor?.(me)) || item.label
                      const Icon = item.icon
                      return (
                        <NavLink
                          key={item.to}
                          to={item.to}
                          end={item.to === '/' || item.to === '/teacher'}
                          title={label}
                          className={({ isActive }) =>
                            cn(
                              'nav-link flex items-center rounded-lg text-sm text-[var(--sidebar-muted)]',
                              collapsed ? 'justify-center px-2 py-2.5' : 'gap-2.5 px-3 py-2.5',
                              isActive && 'bg-white/10 text-white shadow-inner',
                            )
                          }
                        >
                          <Icon size={16} className="shrink-0" />
                          {!collapsed ? label : null}
                        </NavLink>
                      )
                    })}
                  </div>
                </div>
              ))
            : !collapsed && <p className="px-3 py-2 text-xs text-[var(--sidebar-muted)]">加载中…</p>}
        </nav>

        <div className={cn('border-t border-white/10', collapsed ? 'p-1.5' : 'p-3')}>
          <button
            type="button"
            onClick={logout}
            title="退出登录"
            className={cn(
              'flex w-full items-center rounded-lg text-sm text-[var(--sidebar-muted)] outline-none hover:bg-white/10 hover:text-white',
              collapsed ? 'justify-center px-2 py-2.5' : 'gap-2.5 px-3 py-2.5',
            )}
          >
            <LogOut size={16} className="shrink-0" />
            {!collapsed ? '退出登录' : null}
          </button>
        </div>

        {!collapsed ? (
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="调整侧栏宽度"
            onMouseDown={(e) => {
              e.preventDefault()
              dragging.current = true
              document.body.style.cursor = 'col-resize'
              document.body.style.userSelect = 'none'
            }}
            className="absolute right-0 top-0 z-10 h-full w-1.5 cursor-col-resize hover:bg-white/20"
          />
        ) : null}
      </aside>
      <main className="min-w-0 flex-1 overflow-x-hidden p-6 md:p-8">
        <Outlet key={activeStoreId ?? 'all'} />
      </main>
    </div>
  )
}
