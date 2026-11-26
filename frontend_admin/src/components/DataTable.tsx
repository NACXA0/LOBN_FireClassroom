import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, RefreshCw, Search } from 'lucide-react'
import type { ReactNode, SelectHTMLAttributes } from 'react'
import { Button, Card, Input } from './ui'
import { cn } from '@/lib/utils'

export type SortState = { key: string; order: 'asc' | 'desc' }

const selectCls =
  'rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm outline-none focus:border-[var(--primary)] focus:ring-2 focus:ring-[var(--ring)]'

export function FilterSelect({
  className,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={cn(selectCls, className)} {...props}>
      {children}
    </select>
  )
}

export function Toolbar({
  q,
  onQ,
  children,
  placeholder = '检索…',
  onRefresh,
  refreshing,
}: {
  q: string
  onQ: (v: string) => void
  children?: ReactNode
  placeholder?: string
  onRefresh?: () => void
  refreshing?: boolean
}) {
  return (
    <div className="mb-3 flex flex-wrap items-center gap-2">
      <div className="relative max-w-xs flex-1 min-w-[12rem]">
        <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
        <Input
          className="pl-8"
          value={q}
          placeholder={placeholder}
          onChange={(e) => onQ(e.target.value)}
        />
      </div>
      {children}
      {onRefresh ? (
        <Button type="button" variant="outline" disabled={refreshing} onClick={onRefresh} title="刷新">
          <RefreshCw size={14} className={refreshing ? 'animate-spin' : ''} />
          刷新
        </Button>
      ) : null}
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
    <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-slate-600">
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

export function TableEmpty({ colSpan, loading, error, empty = '暂无数据' }: { colSpan: number; loading?: boolean; error?: string; empty?: string }) {
  if (loading) {
    return (
      <tr>
        <td className="px-3 py-8 text-center text-[var(--muted)]" colSpan={colSpan}>
          加载中…
        </td>
      </tr>
    )
  }
  if (error) {
    return (
      <tr>
        <td className="px-3 py-8 text-center text-red-600" colSpan={colSpan}>
          {error}
        </td>
      </tr>
    )
  }
  return (
    <tr>
      <td className="px-3 py-8 text-center text-[var(--muted)]" colSpan={colSpan}>
        {empty}
      </td>
    </tr>
  )
}

export function TableCard({
  headers,
  children,
  footer,
  className,
}: {
  headers: ReactNode
  children: ReactNode
  footer?: ReactNode
  className?: string
}) {
  return (
    <Card className={cn('flex min-h-[min(70vh,calc(100vh-13rem))] flex-col', className)}>
      <div className="min-h-0 flex-1 overflow-auto">
        <table className="w-full text-left text-sm">
          <thead className="sticky top-0 z-[1] bg-white">
            <tr className="border-b border-[var(--border)] text-slate-500">{headers}</tr>
          </thead>
          <tbody>{children}</tbody>
        </table>
      </div>
      {footer ? <div className="shrink-0 border-t border-[var(--border)] pt-3">{footer}</div> : null}
    </Card>
  )
}

export function useSortToggle(initial: SortState = { key: 'id', order: 'desc' }) {
  return initial
}

export function nextSort(current: SortState, key: string): SortState {
  if (current.key === key) {
    return { key, order: current.order === 'asc' ? 'desc' : 'asc' }
  }
  return { key, order: 'desc' }
}
