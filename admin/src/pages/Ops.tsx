import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { Button, Card } from '@/components/ui'

type Health = {
  ok: boolean
  app_env: string
  db_exists: boolean
  db_bytes: number
  face_staging_files: number
  timezone: string
}

export function OpsPage() {
  const [health, setHealth] = useState<Health | null>(null)
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')

  async function load() {
    try {
      setHealth(await api<Health>('/api/admin/ops/health'))
    } catch (e) {
      setMsg(e instanceof Error ? e.message : '加载失败')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  async function run(path: string, label: string) {
    setBusy(label)
    setMsg('')
    try {
      const r = await api<{ ok: boolean; message?: string; path?: string; bytes?: number }>(path, {
        method: 'POST',
      })
      setMsg(r.message || (r.path ? `备份完成 ${r.path}（${r.bytes} 字节）` : '完成'))
      await load()
    } catch (e) {
      setMsg(e instanceof Error ? e.message : '失败')
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">运维</h1>
        <p className="text-sm text-slate-500">云端健康与维护。人脸索引重建在内网监控机执行，不经本后台。</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Card>
          <div className="text-sm text-slate-500">环境</div>
          <div className="text-xl font-semibold">{health?.app_env ?? '—'}</div>
          <div className="text-xs text-slate-400">{health?.timezone}</div>
        </Card>
        <Card>
          <div className="text-sm text-slate-500">数据库</div>
          <div className="text-xl font-semibold">
            {health?.db_exists ? `${Math.round((health.db_bytes || 0) / 1024)} KB` : '缺失'}
          </div>
        </Card>
        <Card>
          <div className="text-sm text-slate-500">人脸暂存文件</div>
          <div className="text-xl font-semibold">{health?.face_staging_files ?? '—'}</div>
        </Card>
      </div>

      <Card className="flex flex-wrap gap-3">
        <Button variant="outline" disabled={!!busy} onClick={() => void load()}>
          刷新状态
        </Button>
        <Button disabled={!!busy} onClick={() => void run('/api/admin/ops/maintenance', 'maint')}>
          {busy === 'maint' ? '清理中…' : '手动清理'}
        </Button>
        <Button disabled={!!busy} onClick={() => void run('/api/admin/ops/backup', 'backup')}>
          {busy === 'backup' ? '备份中…' : '手动备份数据库'}
        </Button>
      </Card>
      {msg ? <p className="text-sm text-slate-600">{msg}</p> : null}
    </div>
  )
}
