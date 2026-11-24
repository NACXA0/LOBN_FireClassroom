import { useState, type FormEvent } from 'react'
import { Pager, SortTh, TableCard, Toolbar } from '@/components/DataTable'
import { Button, FieldLabel, Input, Modal } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api } from '@/lib/api'

type UserRow = {
  id: number
  nickname: string
  phone: string
  face_status: string
  balance_minutes: number
  frozen_minutes: number
}

export function UsersPage() {
  const list = usePagedList<UserRow>('/api/admin/users', { key: 'id', order: 'desc' })
  const [target, setTarget] = useState<UserRow | null>(null)
  const [minutes, setMinutes] = useState('60')
  const [note, setNote] = useState('')

  async function grant(e: FormEvent) {
    e.preventDefault()
    if (!target) return
    await api('/api/admin/ledger/grant', {
      method: 'POST',
      body: JSON.stringify({
        user_id: target.id,
        minutes: Number(minutes),
        idempotency_key: `ui-${target.id}-${Date.now()}`,
        note,
      }),
    })
    setTarget(null)
    setNote('')
    await list.reload()
  }

  if (list.error) return <p className="text-red-600">{list.error}</p>

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">学员</h1>
      <p className="text-sm text-slate-500">
        人脸状态只展示。通道 A：学员小程序上传→云端暂存→总控转监控。通道 B：店员在内网 HA
        <code className="mx-1 rounded bg-slate-100 px-1">/api/lobn_office/face/enroll</code>
        或监控页当面录入（图像不经云端）。开门：小程序按钮或人脸自动（需有效预约）。
      </p>
      <Toolbar q={list.q} onQ={(v) => { list.setQ(v); list.setPage(1) }} placeholder="ID / 昵称 / 手机">
        <select
          className="rounded-md border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={list.filters.face_status || ''}
          onChange={(e) => list.setFilter('face_status', e.target.value)}
        >
          <option value="">全部人脸状态</option>
          <option value="none">none</option>
          <option value="pending">pending</option>
          <option value="accepted">accepted</option>
          <option value="rejected">rejected</option>
        </select>
      </Toolbar>
      <TableCard
        headers={
          <>
            <SortTh label="ID" col="id" sort={list.sort} onSort={list.onSort} />
            <SortTh label="昵称" col="nickname" sort={list.sort} onSort={list.onSort} />
            <SortTh label="人脸" col="face_status" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">余额分</th>
            <th className="px-2 py-2">冻结分</th>
            <th className="px-2 py-2">操作</th>
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((u) => (
          <tr key={u.id} className="border-b border-slate-100">
            <td className="px-2 py-2">{u.id}</td>
            <td className="px-2 py-2">{u.nickname || '—'}</td>
            <td className="px-2 py-2">{u.face_status}</td>
            <td className="px-2 py-2">{u.balance_minutes}</td>
            <td className="px-2 py-2">{u.frozen_minutes}</td>
            <td className="px-2 py-2">
              <Button variant="outline" onClick={() => setTarget(u)}>
                发放时长
              </Button>
            </td>
          </tr>
        ))}
      </TableCard>

      <Modal open={!!target} onOpenChange={(o) => !o && setTarget(null)} title="发放时长">
        <form className="space-y-3" onSubmit={grant}>
          <p className="text-sm text-slate-600">
            学员 #{target?.id} {target?.nickname}
          </p>
          <div>
            <FieldLabel htmlFor="m">分钟</FieldLabel>
            <Input id="m" type="number" min={1} value={minutes} onChange={(e) => setMinutes(e.target.value)} />
          </div>
          <div>
            <FieldLabel htmlFor="n">备注</FieldLabel>
            <Input id="n" value={note} onChange={(e) => setNote(e.target.value)} placeholder="线下收款 / 补偿" />
          </div>
          <Button type="submit" className="w-full">
            确认发放
          </Button>
        </form>
      </Modal>
    </div>
  )
}
