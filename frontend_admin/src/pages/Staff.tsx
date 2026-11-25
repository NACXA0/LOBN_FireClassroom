import { useEffect, useState, type FormEvent } from 'react'
import { Button, FieldLabel, Input, Modal, PageHeader, Section } from '@/components/ui'
import { api } from '@/lib/api'

type Role = { id: number; store_id: number; role: string }
type Account = {
  id: number
  phone: string
  openid_bound: boolean
  is_admin: boolean
  roles: Role[]
}
type Store = { id: number; name: string }

export function StaffPage() {
  const [items, setItems] = useState<Account[]>([])
  const [stores, setStores] = useState<Store[]>([])
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false)
  const [phone, setPhone] = useState('')
  const [storeId, setStoreId] = useState('')
  const [role, setRole] = useState<'manager' | 'ops'>('manager')

  async function load() {
    try {
      const [a, s] = await Promise.all([
        api<{ items: Account[] }>('/api/admin/staff-accounts'),
        api<{ items: Store[] }>('/api/admin/stores'),
      ])
      setItems(a.items || [])
      setStores(s.items || [])
      if (!storeId && s.items?.[0]) setStoreId(String(s.items[0].id))
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  async function onCreate(e: FormEvent) {
    e.preventDefault()
    await api('/api/admin/staff-accounts', {
      method: 'POST',
      body: JSON.stringify({ phone, store_id: Number(storeId), role }),
    })
    setOpen(false)
    setPhone('')
    await load()
  }

  async function removeRole(roleId: number) {
    await api(`/api/admin/staff-roles/${roleId}`, { method: 'DELETE' })
    await load()
  }

  async function removeAccount(id: number) {
    await api(`/api/admin/staff-accounts/${id}`, { method: 'DELETE' })
    await load()
  }

  if (error) return <p className="text-red-600">{error}</p>

  const storeName = (id: number) => stores.find((s) => s.id === id)?.name || `店${id}`

  return (
    <div className="space-y-4">
      <PageHeader
        title="店员角色"
        description="录入店长/运维手机号；对方首次微信扫码授权手机号后绑定。管理员手机号写在服务端 config.admin_phones。"
        actions={<Button onClick={() => setOpen(true)}>许可手机号</Button>}
      />
      <Section title="已许可账号">
        <ul className="space-y-3">
          {items.map((a) => (
            <li key={a.id} className="rounded-xl border border-[var(--border)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-medium">
                    {a.phone}
                    {a.is_admin ? <span className="ml-2 text-xs text-[var(--muted)]">管理员</span> : null}
                  </div>
                  <div className="text-xs text-[var(--muted)]">
                    {a.openid_bound ? '已绑定微信' : '待首次扫码绑定'}
                  </div>
                </div>
                {!a.is_admin ? (
                  <Button variant="ghost" onClick={() => void removeAccount(a.id)}>
                    删除账号
                  </Button>
                ) : null}
              </div>
              <ul className="mt-2 space-y-1 text-sm">
                {a.roles.map((r) => (
                  <li key={r.id} className="flex items-center justify-between gap-2">
                    <span>
                      {storeName(r.store_id)} · {r.role === 'manager' ? '店长' : '运维'}
                    </span>
                    <Button variant="ghost" onClick={() => void removeRole(r.id)}>
                      移除
                    </Button>
                  </li>
                ))}
              </ul>
            </li>
          ))}
          {!items.length ? <p className="text-sm text-[var(--muted)]">暂无店长/运维许可</p> : null}
        </ul>
      </Section>

      <Modal open={open} onOpenChange={setOpen} title="许可店长/运维">
        <form className="space-y-3" onSubmit={onCreate}>
          <div>
            <FieldLabel>手机号</FieldLabel>
            <Input value={phone} onChange={(e) => setPhone(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>门店</FieldLabel>
            <select
              className="w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2"
              value={storeId}
              onChange={(e) => setStoreId(e.target.value)}
            >
              {stores.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <FieldLabel>角色</FieldLabel>
            <select
              className="w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2"
              value={role}
              onChange={(e) => setRole(e.target.value as 'manager' | 'ops')}
            >
              <option value="manager">店长（含改价）</option>
              <option value="ops">运维（不含改价）</option>
            </select>
          </div>
          <Button type="submit">保存</Button>
        </form>
      </Modal>
    </div>
  )
}
