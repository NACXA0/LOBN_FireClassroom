import { useEffect, useState } from 'react'
import { Button, Card, FieldLabel, Input } from '@/components/ui'
import { api } from '@/lib/api'
import { useStore } from '@/lib/storeContext'
import { ToggleRow } from '@/pages/settings/fields'
import type { Settings, SettingsPatch } from '@/pages/settings/types'

type DoorFields = {
  has_gate: boolean
  has_inner: boolean
  gate_tap: boolean
  gate_sense: boolean
  gate_op: 'or' | 'and'
  inner_tap: boolean
  inner_sense: boolean
  inner_op: 'or' | 'and'
}

function DoorPolicyEditor({
  label,
  exists,
  tap,
  sense,
  op,
  onExists,
  onTap,
  onSense,
  onOp,
}: {
  label: string
  exists: boolean
  tap: boolean
  sense: boolean
  op: 'or' | 'and'
  onExists: (v: boolean) => void
  onTap: (v: boolean) => void
  onSense: (v: boolean) => void
  onOp: (v: 'or' | 'and') => void
}) {
  const blocked = exists && !tap && !sense
  return (
    <div className="space-y-3 rounded-xl border border-[var(--border)] p-4">
      <ToggleRow label={`${label} · 本店有此门`} checked={exists} onChange={onExists} />
      {exists ? (
        <>
          <ToggleRow label="点按" hint="小程序首页出现可点的圆" checked={tap} onChange={onTap} />
          <ToggleRow
            label="识别"
            hint="门口刷脸（以后可加指纹/密码/刷卡）"
            checked={sense}
            onChange={onSense}
          />
          {tap && sense ? (
            <div>
              <FieldLabel>两项同时开时的关系</FieldLabel>
              <div className="mt-2 flex flex-wrap gap-2">
                <button
                  type="button"
                  className={`rounded-full px-3 py-1.5 text-sm ${
                    op === 'or'
                      ? 'bg-[var(--primary)] text-white'
                      : 'bg-[var(--surface-high)] text-[var(--muted)]'
                  }`}
                  onClick={() => onOp('or')}
                >
                  或：点按或识别到
                </button>
                <button
                  type="button"
                  className={`rounded-full px-3 py-1.5 text-sm ${
                    op === 'and'
                      ? 'bg-[var(--primary)] text-white'
                      : 'bg-[var(--surface-high)] text-[var(--muted)]'
                  }`}
                  onClick={() => onOp('and')}
                >
                  与：识别到且点按
                </button>
              </div>
            </div>
          ) : null}
          {blocked ? (
            <p className="text-sm text-[var(--danger)]">学员无法开这扇门（点按与识别都关）</p>
          ) : null}
        </>
      ) : null}
    </div>
  )
}

export function AccessTab({ s, patch }: { s: Settings; patch: SettingsPatch }) {
  const { activeStoreId, stores } = useStore()
  const [door, setDoor] = useState<DoorFields | null>(null)
  const [storeName, setStoreName] = useState('')
  const [storeId, setStoreId] = useState<number | null>(null)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [savingDoor, setSavingDoor] = useState(false)

  useEffect(() => {
    const sid = activeStoreId || stores[0]?.id || 0
    if (!sid) {
      setDoor(null)
      setStoreId(null)
      return
    }
    let cancel = false
    api<{ items: Array<DoorFields & { id: number; name: string }> }>('/api/admin/stores')
      .then((d) => {
        if (cancel) return
        const row = (d.items || []).find((x) => x.id === sid) || d.items?.[0]
        if (!row) {
          setDoor(null)
          return
        }
        setStoreId(row.id)
        setStoreName(row.name)
        setDoor({
          has_gate: !!row.has_gate,
          has_inner: !!row.has_inner,
          gate_tap: row.gate_tap !== false,
          gate_sense: !!row.gate_sense,
          gate_op: row.gate_op === 'and' ? 'and' : 'or',
          inner_tap: !!row.inner_tap,
          inner_sense: row.inner_sense !== false,
          inner_op: row.inner_op === 'and' ? 'and' : 'or',
        })
      })
      .catch((e) => setErr(e instanceof Error ? e.message : '加载门店失败'))
    return () => {
      cancel = true
    }
  }, [activeStoreId, stores])

  async function saveDoor() {
    if (!door || !storeId) return
    setSavingDoor(true)
    setErr('')
    setMsg('')
    try {
      await api(`/api/admin/stores/${storeId}`, {
        method: 'PATCH',
        body: JSON.stringify(door),
      })
      setMsg('本店开门策略已保存')
    } catch (e) {
      setErr(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSavingDoor(false)
    }
  }

  return (
    <div className="space-y-4">
      <Card className="space-y-4">
        <div>
          <FieldLabel>提前开门（秒）</FieldLabel>
          <Input
            type="number"
            min={0}
            max={7200}
            value={s.grant_window_lead_sec}
            onChange={(e) => patch({ grant_window_lead_sec: Number(e.target.value) || 0 })}
          />
          <p className="mt-1 text-xs text-[var(--muted)]">全站预约窗口提前量，保存系统设置时一并写入</p>
        </div>
      </Card>

      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold">本店开门组合</h2>
            <p className="text-sm text-[var(--muted)]">
              {storeName ? `当前：${storeName}` : '请先进入门店'} · 直接配置点按与识别，不选场景
            </p>
          </div>
          <Button type="button" disabled={!door || savingDoor} onClick={() => void saveDoor()}>
            {savingDoor ? '保存中…' : '保存本店策略'}
          </Button>
        </div>
        {err ? <p className="text-sm text-red-600">{err}</p> : null}
        {msg ? <p className="text-sm text-[var(--muted)]">{msg}</p> : null}
        {door ? (
          <div className="grid gap-4 lg:grid-cols-2">
            <DoorPolicyEditor
              label="大门"
              exists={door.has_gate}
              tap={door.gate_tap}
              sense={door.gate_sense}
              op={door.gate_op}
              onExists={(v) => setDoor({ ...door, has_gate: v })}
              onTap={(v) => setDoor({ ...door, gate_tap: v })}
              onSense={(v) => setDoor({ ...door, gate_sense: v })}
              onOp={(v) => setDoor({ ...door, gate_op: v })}
            />
            <DoorPolicyEditor
              label="里门"
              exists={door.has_inner}
              tap={door.inner_tap}
              sense={door.inner_sense}
              op={door.inner_op}
              onExists={(v) => setDoor({ ...door, has_inner: v })}
              onTap={(v) => setDoor({ ...door, inner_tap: v })}
              onSense={(v) => setDoor({ ...door, inner_sense: v })}
              onOp={(v) => setDoor({ ...door, inner_op: v })}
            />
          </div>
        ) : (
          <p className="text-sm text-[var(--muted)]">无门店可配置</p>
        )}
      </Card>
    </div>
  )
}
