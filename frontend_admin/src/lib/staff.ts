import { api } from './api'

export type StaffMe = {
  username: string
  actor: string
  role: string
  staff_role?: string
  /** platform = 管理员端（无门店）；store = 已进入某店某身份 */
  console?: 'platform' | 'store'
  is_admin: boolean
  legacy: boolean
  phone: string
  store_ids: number[]
  store_roles: Record<number, string>
  active_store_id: number | null
  is_prod: boolean
  can_edit_price: boolean
  can_manage_stores: boolean
  can_manage_staff: boolean
  can_assign_manager?: boolean
  can_assign_ops?: boolean
  can_store_ops?: boolean
  can_ops: boolean
}

export function isPlatformConsole(me: StaffMe | null | undefined) {
  if (!me) return false
  if (me.console === 'platform') return true
  if (me.console === 'store') return false
  return !!(me.is_admin || me.legacy) && !me.can_store_ops
}

let cached: StaffMe | null = null
let requestId = 0

export async function fetchStaffMe(force = false): Promise<StaffMe> {
  if (cached && !force) return cached
  const id = ++requestId
  const data = await api<StaffMe>('/api/admin/me')
  if (id === requestId) cached = data
  return data
}

export function clearStaffMe(): void
export function clearStaffMe(refetch: true): Promise<StaffMe>
export function clearStaffMe(refetch?: boolean): void | Promise<StaffMe> {
  cached = null
  requestId += 1
  if (refetch) return fetchStaffMe(true)
}

export function getCachedStaffMe() {
  return cached
}
