import { api } from './api'

export type StaffMe = {
  username: string
  actor: string
  role: string
  staff_role?: string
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
  can_ops: boolean
}

let cached: StaffMe | null = null

export async function fetchStaffMe(force = false): Promise<StaffMe> {
  if (cached && !force) return cached
  cached = await api<StaffMe>('/api/admin/me')
  return cached
}

export function clearStaffMe() {
  cached = null
}

export function getCachedStaffMe() {
  return cached
}
