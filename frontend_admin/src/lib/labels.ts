/** 管理端展示用中文标签（仅显示层；后端 actor 仍可为技术键）。 */

export function maskPhone(phone: string | null | undefined): string {
  const p = String(phone || '').replace(/\D/g, '')
  if (p.length >= 7) return `${p.slice(0, 3)}****${p.slice(-4)}`
  return p
}

export function roleLabel(role: string | null | undefined): string {
  const r = (role || '').trim().toLowerCase()
  if (r === 'admin') return '管理员'
  if (r === 'manager') return '店长'
  if (r === 'ops') return '运维'
  if (r === 'teacher') return '教师'
  if (r === 'legacy') return '管理员'
  if (r === 'user' || r === 'student') return '学员'
  if (r === 'staff' || r === 'store') return '店员'
  return role ? String(role) : '店员'
}

/** @deprecated 用 roleLabel */
export const roleLabelZh = roleLabel

/**
 * 审计 actor 键 → 中文身份。
 * 例：138…:admin:store=* → 管理员 · 138****0001
 */
export function formatStaffActor(actor: string | null | undefined, phoneHint?: string): string {
  const raw = (actor || '').trim()
  if (!raw) {
    const m = maskPhone(phoneHint || '')
    return m || '未知'
  }
  if (raw.startsWith('legacy:')) return '管理员'

  const parts = raw.split(':')
  const who = parts[0] || ''
  const role = (parts[1] || '').toLowerCase()
  const phone = /^\d{7,}$/.test(who) ? who : phoneHint || ''
  const label = roleLabel(role || (phone ? 'admin' : ''))
  const masked = maskPhone(phone)
  return masked ? `${label} · ${masked}` : label
}

export function staffDisplayName(me: {
  display_name?: string
  actor?: string
  phone?: string
  staff_role?: string
  legacy?: boolean
  is_admin?: boolean
  is_teacher?: boolean
  console?: string
} | null | undefined): string {
  if (!me) return ''
  if (me.display_name) return me.display_name
  if (me.legacy) return '管理员'
  const role =
    me.console === 'platform' || me.is_admin
      ? 'admin'
      : me.console === 'teacher' || me.is_teacher
        ? 'teacher'
        : me.staff_role
  const label = roleLabel(role)
  const masked = maskPhone(me.phone)
  return masked ? `${label} · ${masked}` : label
}

export function doorStatusLabel(status: string): string {
  const map: Record<string, string> = {
    disconnected: '未连接',
    unknown: '未知',
    open: '开启',
    closed: '关闭',
    fault: '故障',
  }
  return map[status] || status || '—'
}

export function doorRequestStatusLabel(status: string): string {
  const map: Record<string, string> = {
    pending: '待用',
    consumed: '已用',
    expired: '已过期',
    cancelled: '已取消',
  }
  return map[status] || status || '—'
}

export function courseSessionStatusLabel(status: string): string {
  const map: Record<string, string> = {
    pending: '待确认',
    open: '报名中',
    confirmed: '已确认',
    cancelled: '已取消',
    closed: '已结束',
    done: '已结束',
  }
  return map[status] || status || '—'
}

export function senderRoleLabel(role: string): string {
  return roleLabel(role)
}
