/** 店员 ACL：按角色展示能力，与后端 StaffPrincipal 对齐。 */

export type AclRole = 'admin' | 'manager' | 'ops'

export type AclCapability = {
  key: string
  label: string
  admin: boolean
  manager: boolean
  ops: boolean
}

export const ACL_CAPABILITIES: AclCapability[] = [
  { key: 'platform_stores', label: '开通 / 停用门店', admin: true, manager: false, ops: false },
  { key: 'assign_manager', label: '许可店长', admin: true, manager: false, ops: false },
  { key: 'system_settings', label: '系统设置 / 运维', admin: true, manager: false, ops: false },
  { key: 'assign_ops', label: '配置本店运维', admin: false, manager: true, ops: false },
  { key: 'edit_price', label: '改价 / 新建商品', admin: false, manager: true, ops: false },
  { key: 'store_profile', label: '本店资料与客服', admin: false, manager: true, ops: true },
  { key: 'bookings', label: '预约确认 / 取消', admin: false, manager: true, ops: true },
  { key: 'users', label: '学员与权益开通', admin: false, manager: true, ops: true },
  { key: 'teachers', label: '老师与排班', admin: false, manager: true, ops: true },
  { key: 'orders', label: '商品订单与退款审核', admin: false, manager: true, ops: true },
  { key: 'campaigns', label: '营销活动', admin: false, manager: true, ops: true },
  { key: 'door_open', label: '远程开门', admin: false, manager: true, ops: true },
  { key: 'learn', label: '学习内容', admin: false, manager: true, ops: true },
]

export function roleLabel(role: string) {
  if (role === 'admin') return '管理员'
  if (role === 'manager') return '店长'
  if (role === 'ops') return '运维'
  return role
}

export function capabilitiesFor(role: AclRole) {
  return ACL_CAPABILITIES.filter((c) => c[role])
}
