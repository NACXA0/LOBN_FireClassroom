import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { Button } from '@/components/ui'

type Me = {
  bound_store_ids: number[]
  favorite_store_ids: number[]
}

export function TeacherStoresPage() {
  const [me, setMe] = useState<Me | null>(null)
  const [err, setErr] = useState('')

  const reload = () =>
    api<Me>('/api/admin/teacher/me')
      .then(setMe)
      .catch((e) => setErr(e instanceof Error ? e.message : '加载失败'))

  useEffect(() => {
    reload()
  }, [])

  async function toggleFav(storeId: number, on: boolean) {
    await api('/api/admin/teacher/favorites', {
      method: 'POST',
      body: JSON.stringify({ store_id: storeId, on: !on }),
    })
    await reload()
  }

  if (err) return <p className="text-[var(--danger)]">{err}</p>
  if (!me) return <p className="text-[var(--muted)]">加载中…</p>

  const fav = new Set(me.favorite_store_ids || [])

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">门店</h1>
      <p className="text-sm text-[var(--muted)]">店长绑定后才能约课；收藏仅作置顶，不改变权限。</p>
      <ul className="divide-y rounded-xl border bg-[var(--card)]">
        {(me.bound_store_ids || []).map((id) => (
          <li key={id} className="flex items-center justify-between px-4 py-3">
            <span>门店 #{id}</span>
            <Button
              type="button"
             
              variant={fav.has(id) ? 'default' : 'outline'}
              onClick={() => toggleFav(id, fav.has(id))}
            >
              {fav.has(id) ? '已收藏' : '收藏'}
            </Button>
          </li>
        ))}
        {!me.bound_store_ids?.length && (
          <li className="px-4 py-8 text-center text-[var(--muted)]">尚未绑定门店</li>
        )}
      </ul>
    </div>
  )
}
