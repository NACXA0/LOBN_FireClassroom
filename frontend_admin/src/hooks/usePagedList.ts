import { useCallback, useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { nextSort, type SortState } from '@/components/DataTable'

type PageResult<T> = { items: T[]; total: number; page: number; page_size: number }

export function usePagedList<T>(basePath: string, initialSort: SortState, extraParams: Record<string, string> = {}) {
  const [q, setQ] = useState('')
  const [qDebounced, setQDebounced] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize] = useState(20)
  const [sort, setSort] = useState<SortState>(initialSort)
  const [filters, setFilters] = useState<Record<string, string>>(extraParams)
  const [items, setItems] = useState<T[]>([])
  const [total, setTotal] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => setQDebounced(q), 300)
    return () => clearTimeout(t)
  }, [q])

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
        sort: sort.key,
        order: sort.order,
        ...filters,
      })
      if (qDebounced.trim()) params.set('q', qDebounced.trim())
      const data = await api<PageResult<T>>(`${basePath}?${params}`)
      setItems(data.items)
      setTotal(data.total)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }, [basePath, page, pageSize, sort, filters, qDebounced])

  useEffect(() => {
    void load()
  }, [load])

  function onSort(key: string) {
    setSort((s) => nextSort(s, key))
    setPage(1)
  }

  function setFilter(key: string, value: string) {
    setFilters((f) => {
      const next = { ...f }
      if (!value) delete next[key]
      else next[key] = value
      return next
    })
    setPage(1)
  }

  return {
    q,
    setQ,
    page,
    setPage,
    pageSize,
    sort,
    onSort,
    filters,
    setFilter,
    items,
    total,
    error,
    loading,
    reload: load,
  }
}
