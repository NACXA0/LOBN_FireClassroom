import { useEffect, useState, type FormEvent } from 'react'
import { Button, FieldLabel, Input, Modal, PageHeader, Section, Toggle } from '@/components/ui'
import { api, getToken } from '@/lib/api'

type Store = {
  id: number
  name: string
  room_id: number
  address: string
  address_short: string
  latitude: number
  longitude: number
  service_qr_url: string
  has_gate: boolean
  has_inner: boolean
  wifi_ssid: string
  wifi_password: string
  wifi_connect_enabled: boolean
  emergency_phone: string
  printer_enabled: boolean
  enabled: boolean
  has_hmac_secret?: boolean
}

async function uploadFile(file: File): Promise<string> {
  const fd = new FormData()
  fd.append('file', file)
  const token = getToken()
  const res = await fetch('/api/admin/uploads', {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: fd,
  })
  const data = await res.json()
  if (!res.ok) throw new Error(data?.detail || '上传失败')
  return data.url as string
}

export function StoresPage() {
  const [items, setItems] = useState<Store[]>([])
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false)
  const [edit, setEdit] = useState<Store | null>(null)
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const [shortAddr, setShortAddr] = useState('')
  const [lat, setLat] = useState('0')
  const [lng, setLng] = useState('0')
  const [hasGate, setHasGate] = useState(true)
  const [hasInner, setHasInner] = useState(true)
  const [hmacSecret, setHmacSecret] = useState('')

  async function load() {
    try {
      const d = await api<{ items: Store[] }>('/api/admin/stores')
      setItems(d.items || [])
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  async function create(e: FormEvent) {
    e.preventDefault()
    await api('/api/admin/stores', {
      method: 'POST',
      body: JSON.stringify({
        name,
        address,
        address_short: shortAddr,
        latitude: Number(lat) || 0,
        longitude: Number(lng) || 0,
        has_gate: hasGate,
        has_inner: hasInner,
      }),
    })
    setOpen(false)
    setName('')
    await load()
  }

  async function saveEdit(e: FormEvent) {
    e.preventDefault()
    if (!edit) return
    const body: Record<string, unknown> = {
      name: edit.name,
      address: edit.address,
      address_short: edit.address_short,
      latitude: edit.latitude,
      longitude: edit.longitude,
      service_qr_url: edit.service_qr_url,
      has_gate: edit.has_gate,
      has_inner: edit.has_inner,
      wifi_ssid: edit.wifi_ssid,
      wifi_password: edit.wifi_password,
      wifi_connect_enabled: edit.wifi_connect_enabled,
      emergency_phone: edit.emergency_phone,
      printer_enabled: edit.printer_enabled,
      enabled: edit.enabled,
    }
    if (hmacSecret.trim()) body.hmac_secret = hmacSecret.trim()
    await api(`/api/admin/stores/${edit.id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    })
    setEdit(null)
    setHmacSecret('')
    await load()
  }

  if (error) return <p className="text-red-600">{error}</p>

  return (
    <div className="space-y-4">
      <PageHeader
        title="门店"
        description="一门店一教室。门种关掉则小程序不显示对应开门入口。"
        actions={<Button onClick={() => setOpen(true)}>新建门店</Button>}
      />
      <Section title="列表">
        <ul className="space-y-2">
          {items.map((s) => (
            <li
              key={s.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] px-3 py-3 text-sm"
            >
              <div>
                <div className="font-medium">
                  #{s.id} {s.name}{' '}
                  <span className="text-[var(--muted)]">· Room {s.room_id}</span>
                </div>
                <div className="text-[var(--muted)]">
                  {s.address_short || s.address || '无地址'}
                  {s.has_gate ? ' · 大门' : ''}
                  {s.has_inner ? ' · 里门' : ''}
                  {s.has_hmac_secret ? ' · 店级 HMAC' : ' · 全局 HMAC'}
                  {!s.enabled ? ' · 下架' : ''}
                </div>
              </div>
              <Button
                variant="outline"
                onClick={() => {
                  setHmacSecret('')
                  setEdit({ ...s })
                }}
              >
                编辑
              </Button>
            </li>
          ))}
        </ul>
      </Section>

      <Modal open={open} onOpenChange={setOpen} title="新建门店">
        <form className="space-y-3" onSubmit={(e) => void create(e)}>
          <div>
            <FieldLabel>名称</FieldLabel>
            <Input value={name} onChange={(e) => setName(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>地址</FieldLabel>
            <Input value={address} onChange={(e) => setAddress(e.target.value)} />
          </div>
          <div>
            <FieldLabel>短地址</FieldLabel>
            <Input value={shortAddr} onChange={(e) => setShortAddr(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <FieldLabel>纬度</FieldLabel>
              <Input value={lat} onChange={(e) => setLat(e.target.value)} />
            </div>
            <div>
              <FieldLabel>经度</FieldLabel>
              <Input value={lng} onChange={(e) => setLng(e.target.value)} />
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <Toggle checked={hasGate} onCheckedChange={setHasGate} /> 有大门
          </label>
          <label className="flex items-center gap-2 text-sm">
            <Toggle checked={hasInner} onCheckedChange={setHasInner} /> 有里门
          </label>
          <Button type="submit">创建</Button>
        </form>
      </Modal>

      <Modal open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title="编辑门店">
        {edit ? (
          <form className="space-y-3" onSubmit={(e) => void saveEdit(e)}>
            <div>
              <FieldLabel>名称</FieldLabel>
              <Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
            </div>
            <div>
              <FieldLabel>地址</FieldLabel>
              <Input value={edit.address} onChange={(e) => setEdit({ ...edit, address: e.target.value })} />
            </div>
            <div>
              <FieldLabel>短地址</FieldLabel>
              <Input
                value={edit.address_short}
                onChange={(e) => setEdit({ ...edit, address_short: e.target.value })}
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <FieldLabel>纬度</FieldLabel>
                <Input
                  type="number"
                  step="any"
                  value={edit.latitude}
                  onChange={(e) => setEdit({ ...edit, latitude: Number(e.target.value) || 0 })}
                />
              </div>
              <div>
                <FieldLabel>经度</FieldLabel>
                <Input
                  type="number"
                  step="any"
                  value={edit.longitude}
                  onChange={(e) => setEdit({ ...edit, longitude: Number(e.target.value) || 0 })}
                />
              </div>
            </div>
            <div>
              <FieldLabel>Wi‑Fi</FieldLabel>
              <Input
                value={edit.wifi_ssid}
                onChange={(e) => setEdit({ ...edit, wifi_ssid: e.target.value })}
                placeholder="SSID"
              />
              <Input
                className="mt-2"
                value={edit.wifi_password}
                onChange={(e) => setEdit({ ...edit, wifi_password: e.target.value })}
                placeholder="密码"
              />
            </div>
            <div>
              <FieldLabel>客服二维码</FieldLabel>
              <Input
                value={edit.service_qr_url}
                onChange={(e) => setEdit({ ...edit, service_qr_url: e.target.value })}
              />
              <input
                type="file"
                accept="image/*"
                className="mt-2 text-sm"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (!f) return
                  void uploadFile(f).then((url) => setEdit({ ...edit, service_qr_url: url }))
                }}
              />
            </div>
            <label className="flex items-center gap-2 text-sm">
              <Toggle checked={edit.has_gate} onCheckedChange={(v) => setEdit({ ...edit, has_gate: v })} />{' '}
              有大门
            </label>
            <label className="flex items-center gap-2 text-sm">
              <Toggle checked={edit.has_inner} onCheckedChange={(v) => setEdit({ ...edit, has_inner: v })} />{' '}
              有里门
            </label>
            <label className="flex items-center gap-2 text-sm">
              <Toggle checked={edit.enabled} onCheckedChange={(v) => setEdit({ ...edit, enabled: v })} /> 上架
            </label>
            <div>
              <FieldLabel>店级 HMAC（总控密钥；留空不改，填新值覆盖）</FieldLabel>
              <Input
                type="password"
                value={hmacSecret}
                onChange={(e) => setHmacSecret(e.target.value)}
                placeholder={edit.has_hmac_secret ? '已配置 · 输入以更换' : '空则用全局 hmac_cloud_secret'}
              />
            </div>
            <Button type="submit">保存</Button>
          </form>
        ) : null}
      </Modal>
    </div>
  )
}
