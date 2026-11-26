import { useEffect, useState } from 'react'
import { Button, PageHeader } from '@/components/ui'
import { api } from '@/lib/api'
import { useStore } from '@/lib/storeContext'
import { StoreForm, buildStorePatch, type StoreRecord } from '@/pages/StoreForm'

export function StoreProfilePage() {
  const { activeStoreId } = useStore()
  const [store, setStore] = useState<StoreRecord | null>(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [saving, setSaving] = useState(false)
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    setStore(null)
    setMsg('')
    setError('')
    setLoaded(false)
    if (activeStoreId == null) {
      setLoaded(true)
      return
    }
    let cancel = false
    api<{ items: StoreRecord[] }>('/api/admin/stores')
      .then((d) => {
        if (cancel) return
        const row = (d.items || []).find((s) => s.id === activeStoreId)
        if (!row) setError('当前门店不在列表中')
        else setStore(row)
      })
      .catch((e) => {
        if (!cancel) setError(e instanceof Error ? e.message : '加载失败')
      })
      .finally(() => {
        if (!cancel) setLoaded(true)
      })
    return () => {
      cancel = true
    }
  }, [activeStoreId])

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
        body: JSON.stringify(buildStorePatch(store, '', false)),
      })
      setStore(updated)
      setMsg('已保存')
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  if (activeStoreId == null) {
    return (
      <div>
        <PageHeader title="本店" />
        <p className="text-sm text-[var(--muted)]">请先选择门店</p>
      </div>
    )
  }

  if (!loaded || !store) {
    return (
      <div>
        <PageHeader title="本店" />
        <p className={`text-sm ${error ? 'text-red-600' : 'text-[var(--muted)]'}`}>{error || '加载中…'}</p>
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
      <PageHeader
        title="本店"
        actions={
          <Button type="submit" disabled={saving}>
            {saving ? '保存中…' : '保存'}
          </Button>
        }
      />
      {msg ? <p className="text-sm text-[var(--muted)]">{msg}</p> : null}
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
      <StoreForm store={store} onChange={setStore} showName onError={setError} />
    </form>
  )
}
