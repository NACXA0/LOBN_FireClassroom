import { useState, type FormEvent } from 'react'
import { Pager, SortTh, TableCard, Toolbar } from '@/components/DataTable'
import { Button, FieldLabel, Input, Modal, Toggle } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'

type Coupon = { id: number; code: string; title: string; gift_minutes: number; enabled: boolean }

export function CouponsPage() {
  const list = usePagedList<Coupon>('/api/admin/coupons', { key: 'id', order: 'desc' })
  const [open, setOpen] = useState(false)
  const [code, setCode] = useState('')
  const [title, setTitle] = useState('')
  const [gift, setGift] = useState('30')

  async function create(e: FormEvent) {
    e.preventDefault()
    await api('/api/admin/coupons', {
      method: 'POST',
      body: JSON.stringify({ code, title, gift_minutes: Number(gift), enabled: true }),
    })
    setOpen(false)
    setCode('')
    setTitle('')
    await list.reload()
  }

  async function toggle(c: Coupon, enabled: boolean) {
    await api(`/api/admin/coupons/${c.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        code: c.code,
        title: c.title,
        gift_minutes: c.gift_minutes,
        enabled,
      }),
    })
    await list.reload()
  }

  if (list.error) return <p className="text-red-600">{list.error}</p>

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">优惠券</h1>
        <Button onClick={() => setOpen(true)}>新建</Button>
      </div>
      <Toolbar q={list.q} onQ={(v) => { list.setQ(v); list.setPage(1) }} placeholder="券码 / 标题">
        <select
          className="rounded-md border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={list.filters.enabled || ''}
          onChange={(e) => list.setFilter('enabled', e.target.value)}
        >
          <option value="">启用状态</option>
          <option value="true">启用</option>
          <option value="false">停用</option>
        </select>
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="码" col="code" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">标题</th>
            <SortTh label="赠送分" col="gift_minutes" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">启用</th>
            <th className="px-2 py-2">操作</th>
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((c) => (
          <tr key={c.id} className="border-b border-slate-100">
            <td className="px-2 py-2 font-mono text-xs">{c.code}</td>
            <td className="px-2 py-2">{c.title}</td>
            <td className="px-2 py-2">{c.gift_minutes}</td>
            <td className="px-2 py-2">{c.enabled ? '是' : '否'}</td>
            <td className="px-2 py-2">
              <Toggle checked={c.enabled} onCheckedChange={(v) => void toggle(c, v)} />
            </td>
          </tr>
        ))}
      </TableCard>
      <Modal open={open} onOpenChange={setOpen} title="新建优惠券">
        <form className="space-y-3" onSubmit={create}>
          <div>
            <FieldLabel>券码</FieldLabel>
            <Input value={code} onChange={(e) => setCode(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>标题</FieldLabel>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>赠送分钟</FieldLabel>
            <Input type="number" min={0} value={gift} onChange={(e) => setGift(e.target.value)} />
          </div>
          <Button type="submit" className="w-full">
            创建
          </Button>
        </form>
      </Modal>
    </div>
  )
}
