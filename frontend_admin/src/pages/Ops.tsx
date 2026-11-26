import { useEffect, useState } from 'react'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { api } from '@/lib/api'
import { fmtTime } from '@/lib/utils'
import { Button, Card, PageHeader, Stat } from '@/components/ui'

type Health = {
  ok: boolean
  app_env: string
  db_exists: boolean
  db_bytes: number
  face_staging_files: number
  timezone: string
  center_online?: boolean
  center_heartbeat_at?: number
  door_adapter?: string
  hot_persons?: number
}

type Backup = {
  name: string
  bytes: number
  mtime: number
}

type ConfirmKind = 'maint' | 'backup' | null

export function OpsPage() {
  const [health, setHealth] = useState<Health | null>(null)
  const [backups, setBackups] = useState<Backup[]>([])
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')
  const [maintLabel, setMaintLabel] = useState('手动清理')
  const [confirm, setConfirm] = useState<ConfirmKind>(null)

  async function load() {
    try {
      setHealth(await api<Health>('/api/admin/ops/health'))
      const b = await api<{ items: Backup[] }>('/api/admin/ops/backups')
      setBackups(b.items)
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
      if (path.endsWith('/ops/maintenance')) setMaintLabel(r.message || '已安排')
      setConfirm(null)
      await load()
    } catch (e) {
      setMsg(e instanceof Error ? e.message : '失败')
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="系统运维"
        description="生产运行状态与备份。示例数据注入/清除请使用服务器 START.sh 开发菜单。"
      />

      <div className="grid gap-4 stagger sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="环境" value={health?.app_env ?? '—'} hint={health?.timezone} />
        <Stat
          label="数据库"
          value={health?.db_exists ? `${Math.round((health.db_bytes || 0) / 1024)} KB` : '缺失'}
        />
        <Stat label="人脸暂存文件" value={health?.face_staging_files ?? '—'} />
        <Stat
          label="总控"
          value={health?.center_online ? '在线' : '离线'}
          hint={
            health?.center_heartbeat_at
              ? `${health.door_adapter || ''} · ${fmtTime(health.center_heartbeat_at)} · 热名单 ${health.hot_persons ?? 0}`
              : '超过 2 分钟无心跳视为离线'
          }
        />
      </div>

      <Card className="flex flex-wrap gap-3 animate-rise">
        <Button variant="outline" disabled={!!busy} onClick={() => void load()}>
          刷新状态
        </Button>
        <Button disabled={!!busy} onClick={() => setConfirm('maint')}>
          {busy === 'maint' ? '清理中…' : maintLabel}
        </Button>
        <Button disabled={!!busy} onClick={() => setConfirm('backup')}>
          {busy === 'backup' ? '备份中…' : '手动备份数据库'}
        </Button>
      </Card>
      {msg ? <p className="text-sm text-[var(--muted)] animate-fade">{msg}</p> : null}

      <Card>
        <h2 className="mb-3 font-semibold">备份列表</h2>
        <ul className="max-h-64 space-y-2 overflow-y-auto text-sm">
          {backups.length === 0 ? (
            <li className="text-[var(--muted)]">data/backups 暂无文件</li>
          ) : (
            backups.map((b) => (
              <li key={b.name} className="flex justify-between gap-2 border-b border-[var(--border)]/60 py-1.5">
                <span className="font-mono text-xs">{b.name}</span>
                <span className="text-xs text-[var(--muted)]">
                  {Math.round(b.bytes / 1024)} KB · {fmtTime(b.mtime)}
                </span>
              </li>
            ))
          )}
        </ul>
      </Card>

      <ConfirmDialog
        open={confirm === 'maint'}
        onOpenChange={(v) => {
          if (!v) setConfirm(null)
        }}
        title="执行维护清理"
        description="将清理过期人脸暂存等临时文件。请输入「确认」继续。"
        busy={busy === 'maint'}
        onConfirm={() => run('/api/admin/ops/maintenance', 'maint')}
      />
      <ConfirmDialog
        open={confirm === 'backup'}
        onOpenChange={(v) => {
          if (!v) setConfirm(null)
        }}
        title="手动备份数据库"
        description="将在 data/backups 写入一份当前库副本。请输入「确认」继续。"
        confirmLabel="开始备份"
        danger={false}
        busy={busy === 'backup'}
        onConfirm={() => run('/api/admin/ops/backup', 'backup')}
      />
    </div>
  )
}
