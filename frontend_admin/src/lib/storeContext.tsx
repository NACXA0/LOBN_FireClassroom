import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  ApiError,
  getActiveStoreId,
  getAsConsole,
  setActiveStoreId as persistActiveStoreId,
  setAsConsole as persistAsConsole,
} from '@/lib/api'
import { cachedGet, clear as clearQueryCache } from '@/lib/query'
import { clearStaffMe, fetchStaffMe, isPlatformConsole, type StaffMe } from '@/lib/staff'

export type StoreOption = {
  id: number
  name: string
}

type StoreContextValue = {
  activeStoreId: number | null
  setActiveStoreId: (id: number | null) => void
  /** 进入教师控制台（一人多身份时） */
  enterTeacherConsole: () => void
  /** 回到平台端（管理员） */
  enterPlatformConsole: () => void
  stores: StoreOption[]
  me: StaffMe | null
  loading: boolean
}

const StoreContext = createContext<StoreContextValue | null>(null)

/**
 * 选当前工作上下文：
 * - 管理员/legacy：默认平台端（null）；仅在用户主动进入某店时带 as_store_id
 * - as_console=teacher：不进门店
 * - 店长/运维：落在有权限的店
 */
function pickStoreId(me: StaffMe, items: StoreOption[]): number | null {
  const ids = new Set(items.map((store) => store.id))
  const saved = getActiveStoreId()
  if (getAsConsole() === 'teacher' || me.console === 'teacher') return null

  if (me.is_admin || me.legacy) {
    // 平台端无门店概念；只有显式保存过的店才进入门店端
    if (saved != null && ids.has(saved)) return saved
    return null
  }

  // 纯教师：不进门店端
  if (me.is_teacher && !me.can_store_ops && !Object.keys(me.store_roles || {}).length) {
    return null
  }

  if (saved != null && (ids.size === 0 || ids.has(saved))) return saved
  if (me.active_store_id != null && (ids.size === 0 || ids.has(me.active_store_id))) return me.active_store_id
  if (me.store_ids.length) {
    const mine = me.store_ids.find((id) => ids.has(id))
    if (mine != null) return mine
  }
  return items[0]?.id ?? null
}

/** 能否进入该店门店端（管理员可进任意店临席店长；店员仅自己的店）。 */
export function canSelectStore(me: StaffMe | null, storeId: number): boolean {
  if (!me) return false
  if (me.legacy || me.is_admin) return true
  return me.store_ids.includes(storeId)
}

export function storeActingLabel(me: StaffMe | null, storeId: number): string {
  if (!me) return ''
  const roles = me.store_roles as Record<string, string>
  const r = roles[String(storeId)]
  if (r === 'manager') return '店长'
  if (r === 'ops') return '运维'
  if (me.is_admin || me.legacy) return '店长'
  return '店员'
}

async function loadMe(): Promise<StaffMe> {
  try {
    return await fetchStaffMe(true)
  } catch (e) {
    if (e instanceof ApiError && e.status === 403 && getActiveStoreId() != null) {
      persistActiveStoreId(null)
      return clearStaffMe(true)
    }
    throw e
  }
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [activeStoreId, setActiveId] = useState<number | null>(() => getActiveStoreId())
  const [stores, setStores] = useState<StoreOption[]>([])
  const [me, setMe] = useState<StaffMe | null>(null)
  const [loading, setLoading] = useState(true)
  const switchSeq = useRef(0)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        let staff = await loadMe()
        if (cancelled) return
        const listed = await cachedGet<{ items: StoreOption[] }>('/api/admin/store-options')
        if (cancelled) return
        const items = listed.items ?? []
        const nextId = pickStoreId(staff, items)
        if (nextId !== getActiveStoreId()) persistActiveStoreId(nextId)
        // 管理员首次进入：清掉误存的店，保证落在平台端
        if ((staff.is_admin || staff.legacy) && nextId == null && getActiveStoreId() != null) {
          persistActiveStoreId(null)
        }
        if (nextId != null && staff.active_store_id !== nextId && canSelectStore(staff, nextId)) {
          staff = await clearStaffMe(true)
          if (cancelled) return
        }
        setStores(items)
        setActiveId(nextId)
        setMe(staff)
      } catch {
        if (!cancelled) setMe(null)
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const refreshMe = useCallback((ticket: number) => {
    clearQueryCache()
    void clearStaffMe(true)
      .then((next) => {
        if (switchSeq.current === ticket) setMe(next)
      })
      .catch(() => {
        void clearStaffMe(true).then((next) => {
          if (switchSeq.current === ticket) setMe(next)
        })
      })
  }, [])

  const setActiveStoreId = useCallback((id: number | null) => {
    if (id === getActiveStoreId() && getAsConsole() == null) return
    const ticket = ++switchSeq.current
    persistAsConsole(null)
    persistActiveStoreId(id)
    setActiveId(id)
    refreshMe(ticket)
  }, [refreshMe])

  const enterTeacherConsole = useCallback(() => {
    if (getAsConsole() === 'teacher' && getActiveStoreId() == null) return
    const ticket = ++switchSeq.current
    persistAsConsole('teacher')
    setActiveId(null)
    refreshMe(ticket)
  }, [refreshMe])

  const enterPlatformConsole = useCallback(() => {
    if (getActiveStoreId() == null && getAsConsole() == null) return
    const ticket = ++switchSeq.current
    persistAsConsole(null)
    persistActiveStoreId(null)
    setActiveId(null)
    refreshMe(ticket)
  }, [refreshMe])

  const value = useMemo(
    () => ({
      activeStoreId,
      setActiveStoreId,
      enterTeacherConsole,
      enterPlatformConsole,
      stores,
      me,
      loading,
    }),
    [activeStoreId, setActiveStoreId, enterTeacherConsole, enterPlatformConsole, stores, me, loading],
  )

  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>
}

export function useStore() {
  const ctx = useContext(StoreContext)
  if (!ctx) throw new Error('useStore must be used within StoreProvider')
  return ctx
}

export { isPlatformConsole }
