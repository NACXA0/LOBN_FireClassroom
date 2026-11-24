import { useState, type FormEvent } from 'react'
import { Pager, SortTh, TableCard, Toolbar } from '@/components/DataTable'
import { Button, FieldLabel, Input, Modal } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'
import { fmtTime } from '@/lib/utils'

type Voucher = {
  id: number
  code: string
  platform: string
  status: string
  minutes: number
  session: boolean
  bound_user_id: number | null
  created_at: number
}

export function VouchersPage() {
  const list = usePagedList<Voucher>('/api/admin/vouchers', { key: 'id', order: 'desc' })
  const [open, setOpen] = useState(false)
  const [code, setCode] = useState('')
  const [minutes, setMinutes] = useState('60')
  const [session, setSession] = useState(false)

  async function create(e: FormEvent) {
    e.preventDefault()
    await api('/api/admin/vouchers', {
      method: 'POST',
      body: JSON.stringify({ code, minutes: Number(minutes), session, platform: 'self' }),
    })
    setOpen(false)
    setCode('')
    await list.reload()
  }

  if (list.error) return <p className="text-red-600">{list.error}</p>

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">自建券</h1>
          <p className="text-sm text-slate-500">美团/抖音本轮不可用，仅自建券。</p>
        </div>
        <Button onClick={() => setOpen(true)}>新建</Button>
      </div>
      <Toolbar q={list.q} onQ={(v) => { list.setQ(v); list.setPage(1) }} placeholder="券码">
        <select
          className="rounded-md border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={list.filters.status || ''}
          onChange={(e) => list.setFilter('status', e.target.value)}
        >
          <option value="">全部状态</option>
          <option value="unused">unused</option>
          <option value="used">used</option>
        </select>
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="码" col="code" sort={list.sort} onSort={list.onSort} />
            <SortTh label="分钟" col="minutes" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">场次</th>
            <SortTh label="状态" col="status" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">绑定学员</th>
            <SortTh label="创建" col="created_at" sort={list.sort} onSort={list.onSort} />
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((v) => (
          <tr key={v.id} className="border-b border-slate-100">
            <td className="px-2 py-2 font-mono text-xs">{v.code}</td>
            <td className="px-2 py-2">{v.minutes}</td>
            <td className="px-2 py-2">{v.session ? '是' : '否'}</td>
            <td className="px-2 py-2">{v.status}</td>
            <td className="px-2 py-2">{v.bound_user_id ?? '—'}</td>
            <td className="px-2 py-2">{fmtTime(v.created_at)}</td>
          </tr>
        ))}
      </TableCard>
      <Modal open={open} onOpenChange={setOpen} title="新建自建券">
        <form className="space-y-3" onSubmit={create}>
          <div>
            <FieldLabel>券码</FieldLabel>
            <Input value={code} onChange={(e) => setCode(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>分钟（场次券可填 0）</FieldLabel>
            <Input type="number" min={0} value={minutes} onChange={(e) => setMinutes(e.target.value)} />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={session} onChange={(e) => setSession(e.target.checked)} />
            场次型（不自动退）
          </label>
          <Button type="submit" className="w-full">
            创建
          </Button>
        </form>
      </Modal>
    </div>
  )
}
