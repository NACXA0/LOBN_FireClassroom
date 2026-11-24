import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button, Card, Input } from './ui'

export type SortState = { key: string; order: 'asc' | 'desc' }

export function Toolbar({
  q,
  onQ,
  children,
  placeholder = '检索…',
}: {
  q: string
  onQ: (v: string) => void
  children?: ReactNode
  placeholder?: string
}) {
  return (
    <div className="mb-3 flex flex-wrap items-center gap-2">
      <Input
        className="max-w-xs"
        value={q}
        placeholder={placeholder}
        onChange={(e) => onQ(e.target.value)}
      />
      {children}
    </div>
  )
}

export function SortTh({
  label,
  col,
  sort,
  onSort,
}: {
  label: string
  col: string
  sort: SortState
  onSort: (key: string) => void
}) {
  const active = sort.key === col
  const Icon = !active ? ArrowUpDown : sort.order === 'asc' ? ArrowUp : ArrowDown
  return (
    <th className="px-2 py-2 font-medium">
      <button type="button" className="inline-flex items-center gap-1 hover:text-teal-800" onClick={() => onSort(col)}>
        {label}
        <Icon size={14} className={active ? 'text-teal-700' : 'text-slate-400'} />
      </button>
    </th>
  )
}

export function Pager({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number
  pageSize: number
  total: number
  onPage: (p: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <div className="mt-3 flex items-center justify-between text-sm text-slate-600">
      <span>
        共 {total} 条 · 第 {page}/{pages} 页
      </span>
      <div className="flex gap-2">
        <Button variant="outline" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft size={16} />
          上一页
        </Button>
        <Button variant="outline" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          下一页
          <ChevronRight size={16} />
        </Button>
      </div>
    </div>
  )
}

export function TableCard({
  headers,
  children,
  footer,
}: {
  headers: ReactNode
  children: ReactNode
  footer?: ReactNode
}) {
  return (
    <Card>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-slate-500">{headers}</tr>
          </thead>
          <tbody>{children}</tbody>
        </table>
      </div>
      {footer}
    </Card>
  )
}

export function useSortToggle(initial: SortState = { key: 'id', order: 'desc' }) {
  // thin helper kept in-file consumers manage state themselves
  return initial
}

export function nextSort(current: SortState, key: string): SortState {
  if (current.key === key) {
    return { key, order: current.order === 'asc' ? 'desc' : 'asc' }
  }
  return { key, order: 'desc' }
}
