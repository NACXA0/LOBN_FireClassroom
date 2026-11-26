import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { TagEditor } from '@/components/TagEditor'
import { Button, Toggle } from '@/components/ui'
import { api } from '@/lib/api'
import { useStore } from '@/lib/storeContext'
import { StoreForm, buildStorePatch, type StoreRecord } from '@/pages/StoreForm'

export function StoreDetailPage() {
  const { id } = useParams()
  const { setActiveStoreId } = useStore()
  const [store, setStore] = useState<StoreRecord | null>(null)
  const [hmac, setHmac] = useState('')
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [saving, setSaving] = useState(false)
  const [toggling, setToggling] = useState(false)

  useEffect(() => {
    const sid = Number(id)
    setStore(null)
    setHmac('')
    setMsg('')
    setError('')
    if (!Number.isInteger(sid) || sid <= 0) {
      setError('门店不存在')
      return
    }
    let cancel = false
    api<{ items: StoreRecord[] }>('/api/admin/stores')
      .then((d) => {
        if (cancel) return
        const row = (d.items || []).find((s) => s.id === sid)
        if (!row) setError('门店不存在')
        else setStore(row)
      })
      .catch((e) => {
        if (!cancel) setError(e instanceof Error ? e.message : '加载失败')
      })
    return () => {
      cancel = true
    }
  }, [id])

  async function toggleEnabled(next: boolean) {
    if (!store || toggling || saving) return
    setToggling(true)
    setError('')
    setStore((cur) => (cur ? { ...cur, enabled: next } : cur))
    try {
      await api(`/api/admin/stores/${store.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ enabled: next }),
      })
    } catch (e) {
      setStore((cur) => (cur ? { ...cur, enabled: !next } : cur))
      setError(e instanceof Error ? e.message : '保存失败')
    } finally {
      setToggling(false)
    }
  }

  async function save() {
    if (!store || saving) return
    if (!store.name.trim()) {
      setError('请填写名称')
      return
    }
    setSaving(true)
    setError('')
    setMsg('')
    try {
      const updated = await api<StoreRecord>(`/api/admin/stores/${store.id}`, {
        method: 'PATCH',
        body: JSON.stringify(buildStorePatch(store, hmac, true)),
      })
      setStore(updated)
      setHmac('')
      setMsg('已保存')
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  if (!store) {
    return (
      <div>
        <Button variant="outline" asChild>
          <Link to="/stores">返回</Link>
        </Button>
        <p className={`mt-4 text-sm ${error ? 'text-red-600' : 'text-[var(--muted)]'}`}>{error || '加载中…'}</p>
      </div>
    )
  }

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        void save()
      }}
    >
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0 flex-1">
          <Button variant="ghost" asChild>
            <Link to="/stores">返回</Link>
          </Button>
          <input
            value={store.name}
            required
            maxLength={64}
            aria-label="名称"
            onChange={(e) => setStore({ ...store, name: e.target.value })}
            className="mt-2 w-full max-w-md border-0 bg-transparent text-3xl font-normal text-[var(--text)] outline-none"
          />
          <p className="mt-1 text-sm text-[var(--muted)]">
            {store.address_short || '无短地址'} · 教室 {store.room_id}
            {store.has_gate ? ' · 大门' : ' · 无大门'}
            {store.has_inner ? ' · 里门' : ' · 无里门'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className={`flex items-center gap-2 text-sm ${toggling ? 'opacity-50' : ''}`}>
            上架
            <Toggle checked={store.enabled} onCheckedChange={(v) => void toggleEnabled(v)} />
          </label>
          <Button type="button" variant="outline" onClick={() => setActiveStoreId(store.id)}>
            进入此店
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? '保存中…' : '保存'}
          </Button>
        </div>
      </div>
      {msg ? <p className="text-sm text-[var(--muted)]">{msg}</p> : null}
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
      <StoreForm store={store} onChange={setStore} showHmac hmac={hmac} onHmac={setHmac} onError={setError} />
      <TagEditor subject="store" id={store.id} />
    </form>
  )
}
