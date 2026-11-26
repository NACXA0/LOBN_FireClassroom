import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Check, X } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { PrivateNote } from '@/components/PrivateNote'
import { TagEditor } from '@/components/TagEditor'
import { Button, FieldLabel, PageHeader, Section, Segmented } from '@/components/ui'
import { ACL_CAPABILITIES, roleLabel as aclRoleLabel, type AclRole } from '@/lib/acl'
import { api } from '@/lib/api'
import { fetchStaffMe, type StaffMe } from '@/lib/staff'

type Role = { id: number; store_id: number; role: string }
type Account = {
  id: number
  phone: string
  openid_bound: boolean
  is_admin: boolean
  roles: Role[]
}
type Store = { id: number; name: string }

const selectCls = 'w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm'

function roleLabel(role: string) {
  if (role === 'manager') return '店长'
  if (role === 'ops') return '运维'
  return role
}

export function StaffDetailPage() {
  const { id = '' } = useParams()
  const accountId = Number(id)
  const navigate = useNavigate()
  const [me, setMe] = useState<StaffMe | null>(null)
  const [account, setAccount] = useState<Account | null>(null)
  const [stores, setStores] = useState<Store[]>([])
  const [storeId, setStoreId] = useState('')
  const [role, setRole] = useState<'manager' | 'ops'>('ops')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const canAssignManager = !!(me?.can_assign_manager ?? (me?.legacy || me?.is_admin))
  const canAssignOps = !!(me?.can_assign_ops ?? (!me?.is_admin && me?.can_manage_staff))

  const effectiveRoles = useMemo(() => {
    const set = new Set<AclRole>()
    if (account?.is_admin) set.add('admin')
    for (const r of account?.roles || []) {
      if (r.role === 'manager') set.add('manager')
      if (r.role === 'ops') set.add('ops')
    }
    return [...set]
  }, [account])

  async function load() {
    const [a, s, profile] = await Promise.all([
      api<{ items: Account[] }>('/api/admin/staff-accounts'),
      api<{ items: Store[] }>('/api/admin/stores'),
      fetchStaffMe(),
    ])
    setMe(profile)
    const row = (a.items || []).find((item) => item.id === accountId) ?? null
    setAccount(row)
    setStores(s.items || [])
    if (!row) setError('店员不存在')
    if (s.items?.[0] && !storeId) setStoreId(String(s.items[0].id))
    const defaultRole = profile.can_assign_manager || profile.is_admin || profile.legacy ? 'manager' : 'ops'
    if (!(profile.can_assign_manager || profile.legacy || profile.is_admin)) {
      setRole('ops')
    } else if (!(profile.can_assign_ops || profile.legacy)) {
      setRole('manager')
    } else {
      setRole(defaultRole)
    }
  }

  useEffect(() => {
    if (!Number.isInteger(accountId) || accountId <= 0) {
      setError('店员不存在')
      return
    }
    load().catch((e) => setError(e instanceof Error ? e.message : '加载失败'))
  }, [accountId])

  function storeName(store: number) {
    return stores.find((s) => s.id === store)?.name || `店${store}`
  }

  async function upsert(e: FormEvent) {
    e.preventDefault()
    if (!account || !storeId) return
    const nextRole = canAssignManager && !canAssignOps ? 'manager' : role === 'manager' && canAssignManager ? 'manager' : 'ops'
    setBusy(true)
    setError('')
    try {
      await api('/api/admin/staff-accounts', {
        method: 'POST',
        body: JSON.stringify({ phone: account.phone, store_id: Number(storeId), role: nextRole }),
      })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存失败')
    } finally {
      setBusy(false)
    }
  }

  async function removeRole(roleId: number) {
    setBusy(true)
    setError('')
    try {
      await api(`/api/admin/staff-roles/${roleId}`, { method: 'DELETE' })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : '移除失败')
    } finally {
      setBusy(false)
    }
  }

  async function removeAccount() {
    if (!account || account.is_admin) return
    if (!confirm('删除该店员账号？')) return
    setBusy(true)
    try {
      await api(`/api/admin/staff-accounts/${account.id}`, { method: 'DELETE' })
      navigate('/staff')
    } catch (err) {
      setError(err instanceof Error ? err.message : '删除失败')
      setBusy(false)
    }
  }

  function hasCap(capKey: string) {
    return effectiveRoles.some((r) => {
      const cap = ACL_CAPABILITIES.find((c) => c.key === capKey)
      return !!cap?.[r]
    })
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title={account?.phone || (id ? `店员 #${id}` : '店员')}
        actions={
          <Button variant="outline" asChild>
            <Link to="/staff">返回</Link>
          </Button>
        }
      />
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
      <div className="space-y-4">
          <Section title="资料">
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-[var(--muted)]">手机</dt>
                <dd>{account?.phone || '—'}</dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">微信</dt>
                <dd>{account ? (account.openid_bound ? '已绑定' : '未绑定') : '—'}</dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">身份</dt>
                <dd>{account?.is_admin ? '管理员' : '店员'}</dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">生效角色</dt>
                <dd>
                  {effectiveRoles.length
                    ? effectiveRoles.map((r) => aclRoleLabel(r)).join(' · ')
                    : '无'}
                </dd>
              </div>
            </dl>
          </Section>

          <Section title="门店身份">
            <p className="mb-3 text-sm text-[var(--muted)]">
              一店一身份：{canAssignManager && !canAssignOps ? '管理员许可店长（一店一店长）' : '店长配置运维'}。
            </p>
            <ul className="space-y-2 text-sm">
              {(account?.roles || []).map((r) => (
                <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[var(--bg)] px-3 py-2">
                  <span>
                    {storeName(r.store_id)} · {roleLabel(r.role)}
                  </span>
                  {(canAssignManager || (canAssignOps && r.role === 'ops')) && !account?.is_admin ? (
                    <Button variant="ghost" disabled={busy} onClick={() => void removeRole(r.id)}>
                      移除
                    </Button>
                  ) : null}
                </li>
              ))}
              {!account?.roles.length ? <li className="text-[var(--muted)]">还没有门店身份</li> : null}
            </ul>
            {(canAssignManager || canAssignOps) && account && !account.is_admin ? (
              <form className="mt-3 space-y-3" onSubmit={(e) => void upsert(e)}>
                <div>
                  <FieldLabel>许可到门店</FieldLabel>
                  {stores.length <= 6 ? (
                    <Segmented
                      value={storeId}
                      onChange={setStoreId}
                      options={stores.map((s) => ({ value: String(s.id), label: s.name }))}
                    />
                  ) : (
                    <select className={selectCls} value={storeId} onChange={(e) => setStoreId(e.target.value)}>
                      {stores.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
                <p className="text-sm text-[var(--muted)]">
                  将设为「{canAssignManager && !canAssignOps ? '店长' : roleLabel(role)}」
                  {canAssignManager && !canAssignOps ? '（替换该店原店长）' : ''}
                </p>
                <Button type="submit" disabled={busy || !account}>
                  保存身份
                </Button>
              </form>
            ) : null}
            {account && !account.is_admin && canAssignManager ? (
              <Button variant="danger" disabled={busy} onClick={() => void removeAccount()}>
                删除账号
              </Button>
            ) : null}
          </Section>

          <Section title="ACL 权限">
            <p className="mb-3 text-sm text-[var(--muted)]">
              按当前账号生效角色汇总。管理员只管平台；店长/运维仅本店运营。
            </p>
            <div className="overflow-x-auto rounded-lg border border-[var(--border)]">
              <table className="w-full min-w-[28rem] text-left text-sm">
                <thead className="bg-[var(--bg)] text-[var(--muted)]">
                  <tr>
                    <th className="px-3 py-2 font-medium">能力</th>
                    <th className="px-3 py-2 font-medium">当前</th>
                    <th className="px-3 py-2 font-medium">管理员</th>
                    <th className="px-3 py-2 font-medium">店长</th>
                    <th className="px-3 py-2 font-medium">运维</th>
                  </tr>
                </thead>
                <tbody>
                  {ACL_CAPABILITIES.map((cap) => {
                    const ok = hasCap(cap.key)
                    return (
                      <tr key={cap.key} className="border-t border-[var(--border)]">
                        <td className="px-3 py-2">{cap.label}</td>
                        <td className="px-3 py-2">
                          {ok ? (
                            <Check size={16} className="text-emerald-600" aria-label="有" />
                          ) : (
                            <X size={16} className="text-slate-300" aria-label="无" />
                          )}
                        </td>
                        <td className="px-3 py-2 text-[var(--muted)]">{cap.admin ? '✓' : '—'}</td>
                        <td className="px-3 py-2 text-[var(--muted)]">{cap.manager ? '✓' : '—'}</td>
                        <td className="px-3 py-2 text-[var(--muted)]">{cap.ops ? '✓' : '—'}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Section>
          {Number.isInteger(accountId) && accountId > 0 ? (
            <>
              <TagEditor subject="staff" id={accountId} />
              <PrivateNote subject="staff" id={accountId} />
            </>
          ) : null}
      </div>
    </div>
  )
}
