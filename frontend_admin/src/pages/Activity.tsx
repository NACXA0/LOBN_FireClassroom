import { FilterSelect, Pager, SortTh, TableCard, TableEmpty, Toolbar } from '@/components/DataTable'
import { usePagedList } from '@/hooks/usePagedList'
import { fmtTime } from '@/lib/utils'
import { PageHeader } from '@/components/ui'

type EventRow = {
  id: number
  ts: number
  actor: string
  action: string
  detail: string
  ref_type: string
  ref_id: string
}

type DoorReq = {
  id: number
  grant_id: string
  user_id: number
  status: string
  result?: string
  passage_people?: number
  passage_strangers?: number
  created_at: number
  consumed_at: number
}

const actionLabel: Record<string, string> = {
  settings_update: '更新设置',
  booking_cancel: '取消预约',
  booking_confirm: '确认预约',
  wecom_fail: '企微失败',
  wecom_skip: '企微跳过',
  invoice_issued: '发票已开',
  invoice_rejected: '发票驳回',
  date_override: '停约日',
  date_override_delete: '删除停约日',
  staff_door_open: '店员开门',
  staff_role_upsert: '店员角色',
}

const resultLabel: Record<string, string> = {
  opened: '已开',
  denied: '拒绝',
  unknown: '未知',
  '': '—',
}

export function ActivityPage() {
  const events = usePagedList<EventRow>('/api/admin/events', { key: 'ts', order: 'desc' })
  const doors = usePagedList<DoorReq>('/api/admin/door-requests', { key: 'id', order: 'desc' })

  return (
    <div className="space-y-5">
      <PageHeader title="通知日志" description="管理事件与开门请求。" />

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-3">
          <h2 className="font-semibold">管理事件</h2>
          <Toolbar
            q={events.q}
            onQ={(v) => {
              events.setQ(v)
              events.setPage(1)
            }}
            placeholder="动作 / 操作者"
            onRefresh={() => void events.reload()}
            refreshing={events.loading}
          >
            <FilterSelect
              value={events.filters.action || ''}
              onChange={(e) => events.setFilter('action', e.target.value)}
            >
              <option value="">全部动作</option>
              {Object.entries(actionLabel).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </FilterSelect>
          </Toolbar>
          <TableCard
            headers={
              <>
                <SortTh label="时间" col="ts" sort={events.sort} onSort={events.onSort} />
                <SortTh label="动作" col="action" sort={events.sort} onSort={events.onSort} />
                <th className="px-2 py-2">详情</th>
              </>
            }
            footer={<Pager page={events.page} pageSize={events.pageSize} total={events.total} onPage={events.setPage} />}
          >
            {events.items.map((e) => (
              <tr key={e.id} className="border-b border-slate-100">
                <td className="px-2 py-2 text-xs text-[var(--muted)] whitespace-nowrap">{fmtTime(e.ts)}</td>
                <td className="px-2 py-2 font-medium">{actionLabel[e.action] || e.action}</td>
                <td className="px-2 py-2 text-xs text-[var(--muted)]">
                  {e.actor}
                  {e.detail ? ` · ${e.detail}` : ''}
                  {e.ref_id ? ` · ${e.ref_type}:${e.ref_id}` : ''}
                </td>
              </tr>
            ))}
            {!events.items.length ? (
              <TableEmpty colSpan={3} loading={events.loading} error={events.error} empty="暂无记录" />
            ) : null}
          </TableCard>
        </div>

        <div className="space-y-3">
          <h2 className="font-semibold">开门请求</h2>
          <Toolbar
            q={doors.q}
            onQ={(v) => {
              doors.setQ(v)
              doors.setPage(1)
            }}
            placeholder="grant / 学员"
            onRefresh={() => void doors.reload()}
            refreshing={doors.loading}
          >
            <FilterSelect
              value={doors.filters.status || ''}
              onChange={(e) => doors.setFilter('status', e.target.value)}
            >
              <option value="">全部状态</option>
              <option value="pending">pending</option>
              <option value="consumed">consumed</option>
              <option value="expired">expired</option>
              <option value="cancelled">cancelled</option>
            </FilterSelect>
          </Toolbar>
          <TableCard
            headers={
              <>
                <SortTh label="ID" col="id" sort={doors.sort} onSort={doors.onSort} />
                <th className="px-2 py-2">授权</th>
                <SortTh label="状态" col="status" sort={doors.sort} onSort={doors.onSort} />
                <SortTh label="时间" col="created_at" sort={doors.sort} onSort={doors.onSort} />
              </>
            }
            footer={<Pager page={doors.page} pageSize={doors.pageSize} total={doors.total} onPage={doors.setPage} />}
          >
            {doors.items.map((d) => (
              <tr key={d.id} className="border-b border-slate-100">
                <td className="px-2 py-2 font-mono text-xs">{d.id}</td>
                <td className="px-2 py-2 text-xs">
                  <div className="font-mono">{d.grant_id}</div>
                  <div className="text-[var(--muted)]">学员 {d.user_id}</div>
                </td>
                <td className="px-2 py-2 text-xs">
                  {d.status}
                  {d.result ? ` · ${resultLabel[d.result] || d.result}` : ''}
                </td>
                <td className="px-2 py-2 text-xs text-[var(--muted)]">
                  {fmtTime(d.created_at)}
                  {d.consumed_at ? ` → ${fmtTime(d.consumed_at)}` : ''}
                </td>
              </tr>
            ))}
            {!doors.items.length ? (
              <TableEmpty colSpan={4} loading={doors.loading} error={doors.error} empty="暂无请求" />
            ) : null}
          </TableCard>
        </div>
      </div>
    </div>
  )
}
