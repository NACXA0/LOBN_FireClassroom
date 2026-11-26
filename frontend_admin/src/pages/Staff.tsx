import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { FilterSelect, Pager, SortTh, TableCard, TableEmpty, Toolbar, nextSort, type SortState } from '@/components/DataTable'
import { Drawer } from '@/components/Drawer'
import { NoteCell } from '@/components/NoteCell'
import { PrivateNote } from '@/components/PrivateNote'
import { TagCell, TagEditor, useTagMap } from '@/components/TagEditor'
import { Button, FieldLabel, Input, Modal, PageHeader, Segmented } from '@/components/ui'
import { api } from '@/lib/api'
import { fetchStaffMe, type StaffMe } from '@/lib/staff'
import { useStore } from '@/lib/storeContext'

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
const PAGE_SIZE = 20

function roleLabel(role: string) {
  if (role === 'manager') return '店长'
  if (role === 'ops') return '运维'
  return role
}

export function StaffPage() {
  const { activeStoreId } = useStore()
  const [me, setMe] = useState<StaffMe | null>(null)
  const [items, setItems] = useState<Account[]>([])
  const [stores, setStores] = useState<Store[]>([])
  const [flags, setFlags] = useState<Set<number>>(new Set())
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [phone, setPhone] = useState('')
  const [storeId, setStoreId] = useState('')
  const [active, setActive] = useState<Account | null>(null)
  const [formError, setFormError] = useState('')
  const [q, setQ] = useState('')
  const [qDebounced, setQDebounced] = useState('')
  const [roleFilter, setRoleFilter] = useState('')
  const [bindFilter, setBindFilter] = useState('')
  const [sort, setSort] = useState<SortState>({ key: 'id', order: 'desc' })
  const [page, setPage] = useState(1)

  useEffect(() => {
    const t = window.setTimeout(() => setQDebounced(q), 250)
    return () => window.clearTimeout(t)
  }, [q])
  const [removeRoleId, setRemoveRoleId] = useState<number | null>(null)
  const [removeBusy, setRemoveBusy] = useState(false)
  const tagMap = useTagMap('staff', items.map((x) => x.id))

  const canAssignManager = !!(me?.can_assign_manager ?? (me?.legacy || me?.is_admin))
  const canAssignOps = !!(me?.can_assign_ops ?? (!me?.is_admin && me?.can_manage_staff))
  const fixedRole: 'manager' | 'ops' = canAssignManager && !canAssignOps ? 'manager' : 'ops'

  /** 管理员与门店无关：不进入门店身份表；单独区块展示。 */
  const platformAdmins = useMemo(() => items.filter((a) => a.is_admin), [items])
  const storeStaff = useMemo(() => items.filter((a) => !a.is_admin), [items])

  const filtered = useMemo(() => {
    const needle = qDebounced.trim()
    const source = roleFilter === 'admin' ? platformAdmins : storeStaff
    let rows = source.filter((a) => {
      if (needle && !a.phone.includes(needle) && !a.roles.some((r) => roleLabel(r.role).includes(needle))) {
        return false
      }
      if (roleFilter === 'admin') return true
      if (roleFilter === 'manager' && !a.roles.some((r) => r.role === 'manager')) return false
      if (roleFilter === 'ops' && !a.roles.some((r) => r.role === 'ops')) return false
      if (bindFilter === 'bound' && !a.openid_bound) return false
      if (bindFilter === 'unbound' && a.openid_bound) return false
      return true
    })
    const dir = sort.order === 'asc' ? 1 : -1
    rows = [...rows].sort((a, b) => {
      if (sort.key === 'phone') return a.phone.localeCompare(b.phone) * dir
      if (sort.key === 'openid') return (Number(a.openid_bound) - Number(b.openid_bound)) * dir
      if (sort.key === 'roles') return (a.roles.length - b.roles.length) * dir
      return (a.id - b.id) * dir
    })
    return rows
  }, [platformAdmins, storeStaff, qDebounced, roleFilter, bindFilter, sort])

  const total = filtered.length
  const pageItems = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  useEffect(() => {
    setPage(1)
  }, [qDebounced, roleFilter, bindFilter, sort.key, sort.order])

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [a, s, profile] = await Promise.all([
        api<{ items: Account[] }>('/api/admin/staff-accounts'),
        api<{ items: Store[] }>('/api/admin/stores'),
        fetchStaffMe(),
      ])
      setMe(profile)
      const accounts = a.items || []
      setItems(accounts)
      setStores(s.items || [])
      setActive((cur) => (cur ? accounts.find((item) => item.id === cur.id) ?? cur : cur))
      const preferred = activeStoreId || s.items?.[0]?.id
      if (preferred) setStoreId(String(preferred))
      const ids = accounts.map((item) => item.id)
      if (ids.length) {
        const flagged = await api<{ ids: number[] }>('/api/admin/private-notes/staff/flags', {
          method: 'POST',
          body: JSON.stringify({ ids }),
        }).catch(() => ({ ids: [] as number[] }))
        setFlags(new Set(flagged.ids || []))
      } else {
        setFlags(new Set())
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  function storeName(id: number) {
    return stores.find((s) => s.id === id)?.name || `店${id}`
  }

  async function onCreate(e: FormEvent) {
    e.preventDefault()
    setFormError('')
    try {
      await api('/api/admin/staff-accounts', {
        method: 'POST',
        body: JSON.stringify({ phone, store_id: Number(storeId), role: fixedRole }),
      })
      setOpen(false)
      setPhone('')
      await load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '保存失败')
    }
  }

  async function confirmRemoveRole() {
    if (removeRoleId == null) return
    setRemoveBusy(true)
    setFormError('')
    try {
      await api(`/api/admin/staff-roles/${removeRoleId}`, { method: 'DELETE' })
      setRemoveRoleId(null)
      await load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '移除失败')
    } finally {
      setRemoveBusy(false)
    }
  }

  if (error && !items.length) return <p className="text-red-600">{error}</p>

  return (
    <div className="space-y-4">
      <PageHeader
        title={canAssignManager && !canAssignOps ? '店长' : '店员'}
        description={
          canAssignManager && !canAssignOps
            ? '一店一店长。平台管理员在配置文件 admin_phones，与门店身份无关。'
            : canAssignOps
              ? '为本店配置运维账号。'
              : '店员许可'
        }
        actions={<Button onClick={() => setOpen(true)}>许可手机号</Button>}
      />
      {canAssignManager && platformAdmins.length > 0 && roleFilter !== 'manager' && roleFilter !== 'ops' ? (
        <div className="rounded-xl border border-amber-200/80 bg-amber-50/50 px-4 py-3">
          <div className="mb-2 text-sm font-medium text-amber-950">平台管理员（与门店无关）</div>
          <ul className="flex flex-wrap gap-2 text-sm">
            {platformAdmins.map((a) => (
              <li key={a.id} className="rounded-full bg-white px-3 py-1 text-amber-950 shadow-sm">
                {a.phone}
                <span className="ml-2 text-xs text-[var(--muted)]">{a.openid_bound ? '已绑微信' : '未绑微信'}</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-amber-900/70">增删管理员请改 config.yaml 的 admin_phones，不在此表按门店配置。</p>
        </div>
      ) : null}
      <Toolbar q={q} onQ={setQ} placeholder="手机号 / 身份" onRefresh={() => void load()} refreshing={loading}>
        <Segmented
          value={roleFilter === 'admin' ? '' : roleFilter}
          onChange={(v) => setRoleFilter(v === 'admin' ? '' : v)}
          options={[
            { value: '', label: '门店身份' },
            { value: 'manager', label: '店长' },
            { value: 'ops', label: '运维' },
          ]}
        />
        <Segmented
          value={bindFilter}
          onChange={setBindFilter}
          options={[
            { value: '', label: '微信不限' },
            { value: 'bound', label: '已绑定' },
            { value: 'unbound', label: '未绑定' },
          ]}
        />
        <FilterSelect
          value={`${sort.key}:${sort.order}`}
          onChange={(e) => {
            const [key, order] = e.target.value.split(':')
            setSort({ key, order: order === 'asc' ? 'asc' : 'desc' })
          }}
        >
          <option value="id:desc">新建优先</option>
          <option value="phone:asc">手机号</option>
          <option value="openid:desc">已绑定优先</option>
          <option value="roles:desc">身份数</option>
        </FilterSelect>
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="手机" col="phone" sort={sort} onSort={(k) => setSort(nextSort(sort, k))} />
            <SortTh label="微信" col="openid" sort={sort} onSort={(k) => setSort(nextSort(sort, k))} />
            <SortTh label="门店身份" col="roles" sort={sort} onSort={(k) => setSort(nextSort(sort, k))} />
            <th className="px-2 py-2">标签</th>
            <th className="px-2 py-2">备注</th>
            <th className="px-2 py-2">操作</th>
          </>
        }
        footer={<Pager page={page} pageSize={PAGE_SIZE} total={total} onPage={setPage} />}
      >
        {pageItems.length === 0 ? (
          <TableEmpty colSpan={6} loading={loading} error={error} empty="暂无" />
        ) : (
          pageItems.map((a) => (
            <tr
              key={a.id}
              className="cursor-pointer border-b border-slate-100 hover:bg-[var(--primary-soft)]/40"
              onClick={() => {
                setFormError('')
                setActive(a)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') setActive(a)
              }}
              tabIndex={0}
            >
              <td className="px-2 py-2 font-medium">{a.phone}</td>
              <td className="px-2 py-2">{a.openid_bound ? '已绑定' : '未绑定'}</td>
              <td className="px-2 py-2">
                <div className="flex flex-wrap gap-1">
                  {a.roles.map((r) => (
                    <span
                      key={r.id}
                      className="rounded-full bg-[var(--primary-soft)] px-2 py-0.5 text-xs text-[var(--primary)]"
                    >
                      {storeName(r.store_id)} · {roleLabel(r.role)}
                    </span>
                  ))}
                  {!a.roles.length ? <span className="text-[var(--muted)]">—</span> : null}
                </div>
              </td>
              <td className="px-2 py-2">
                <TagCell
                  subject="staff"
                  id={a.id}
                  tags={tagMap.map[String(a.id)]}
                  onChange={(id, tags) => tagMap.setFor(id, tags)}
                />
              </td>
              <td className="px-2 py-2">
                <NoteCell
                  subject="staff"
                  id={a.id}
                  flagged={flags.has(a.id)}
                  onFlagChange={(id, has) => {
                    setFlags((prev) => {
                      const next = new Set(prev)
                      if (has) next.add(id)
                      else next.delete(id)
                      return next
                    })
                  }}
                />
              </td>
              <td className="px-2 py-2" onClick={(e) => e.stopPropagation()}>
                <Button variant="outline" asChild>
                  <Link to={`/staff/${a.id}`}>详情</Link>
                </Button>
              </td>
            </tr>
          ))
        )}
      </TableCard>

      <Drawer
        open={!!active}
        onOpenChange={(next) => {
          if (!next) setActive(null)
        }}
        title={active?.phone || '店员'}
        footer={
          active ? (
            <Button variant="outline" asChild>
              <Link to={`/staff/${active.id}`}>档案</Link>
            </Button>
          ) : null
        }
      >
        {active ? (
          <div className="space-y-4">
            <p className="text-sm text-[var(--muted)]">{active.openid_bound ? '已绑定微信' : '待首次扫码绑定'}</p>
            <div>
              <div className="mb-2 text-sm font-medium">门店身份</div>
              <ul className="space-y-2 text-sm">
                {active.roles.map((r) => (
                  <li key={r.id} className="flex items-center justify-between gap-2 rounded-lg bg-[var(--bg)] px-3 py-2">
                    <span>
                      {storeName(r.store_id)} · {roleLabel(r.role)}
                    </span>
                    {(canAssignManager || (canAssignOps && r.role === 'ops')) && !active.is_admin ? (
                      <Button variant="ghost" onClick={() => setRemoveRoleId(r.id)}>
                        移除
                      </Button>
                    ) : null}
                  </li>
                ))}
                {!active.roles.length ? <li className="text-[var(--muted)]">还没有门店身份</li> : null}
              </ul>
              <p className="mt-2 text-xs text-[var(--muted)]">
                {canAssignManager && !canAssignOps
                  ? '一店一店长。更换店长请许可新手机号，旧店长身份会自动替换。'
                  : '运维可移除；店长身份由管理员管理。'}
              </p>
            </div>
            {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
            <TagEditor
              subject="staff"
              id={active.id}
              compact
              onChange={(tags) => tagMap.setFor(active.id, tags)}
            />
            <PrivateNote
              subject="staff"
              id={active.id}
              compact
              onSaved={(has) => {
                setFlags((prev) => {
                  const next = new Set(prev)
                  if (has) next.add(active.id)
                  else next.delete(active.id)
                  return next
                })
              }}
            />
          </div>
        ) : null}
      </Drawer>

      <Modal
        open={open}
        onOpenChange={setOpen}
        title={fixedRole === 'manager' ? '许可店长' : '许可运维'}
      >
        <form className="space-y-3" onSubmit={(e) => void onCreate(e)}>
          <div>
            <FieldLabel>手机号</FieldLabel>
            <Input value={phone} onChange={(e) => setPhone(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>门店</FieldLabel>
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
            将许可为「{fixedRole === 'manager' ? '店长' : '运维'}」
            {fixedRole === 'manager' ? '（该店原店长会被替换）' : ''}
          </p>
          {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
          <Button type="submit">保存</Button>
        </form>
      </Modal>

      <ConfirmDialog
        open={removeRoleId != null}
        onOpenChange={(v) => {
          if (!v) setRemoveRoleId(null)
        }}
        title="移除门店身份"
        description="移除后对方将无法再以该身份登录对应门店。请输入「确认」继续。"
        busy={removeBusy}
        onConfirm={confirmRemoveRole}
      />
    </div>
  )
}
