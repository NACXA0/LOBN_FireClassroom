import { useRef, useState } from 'react'
import { PhoneListEditor } from '@/components/InteractiveFields'
import { Card, FieldLabel, Input, Toggle } from '@/components/ui'
import { uploadFile } from '@/lib/upload'

export type StoreRecord = {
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
  gate_tap: boolean
  gate_sense: boolean
  gate_op: 'or' | 'and'
  inner_tap: boolean
  inner_sense: boolean
  inner_op: 'or' | 'and'
  wifi_ssid: string
  wifi_password: string
  wifi_connect_enabled: boolean
  service_phones: string
  emergency_phone: string
  printer_enabled: boolean
  enabled: boolean
  has_hmac_secret?: boolean
}

export function buildStorePatch(store: StoreRecord, hmac: string, includeEnabled: boolean) {
  const body: Record<string, unknown> = {
    name: store.name.trim(),
    address: store.address.trim(),
    address_short: store.address_short.trim(),
    latitude: Number(store.latitude) || 0,
    longitude: Number(store.longitude) || 0,
    service_qr_url: store.service_qr_url.trim(),
    has_gate: store.has_gate,
    has_inner: store.has_inner,
    gate_tap: store.gate_tap !== false,
    gate_sense: !!store.gate_sense,
    gate_op: store.gate_op === 'and' ? 'and' : 'or',
    inner_tap: !!store.inner_tap,
    inner_sense: store.inner_sense !== false,
    inner_op: store.inner_op === 'and' ? 'and' : 'or',
    wifi_ssid: store.wifi_ssid.trim(),
    wifi_password: store.wifi_password,
    wifi_connect_enabled: store.wifi_connect_enabled,
    service_phones: store.service_phones || '[]',
    emergency_phone: store.emergency_phone.trim(),
    printer_enabled: store.printer_enabled,
  }
  if (includeEnabled) body.enabled = store.enabled
  const secret = hmac.trim()
  if (secret) body.hmac_secret = secret
  return body
}

export function StoreForm({
  store,
  onChange,
  showName = false,
  showHmac = false,
  hmac = '',
  onHmac,
  onError,
}: {
  store: StoreRecord
  onChange: (next: StoreRecord) => void
  showName?: boolean
  showHmac?: boolean
  hmac?: string
  onHmac?: (value: string) => void
  onError?: (message: string) => void
}) {
  const [uploading, setUploading] = useState(false)
  const latest = useRef(store)
  latest.current = store

  async function onQr(file: File) {
    setUploading(true)
    try {
      const url = await uploadFile(file)
      onChange({ ...latest.current, service_qr_url: url })
    } catch (e) {
      onError?.(e instanceof Error ? e.message : '上传失败')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="space-y-4">
      {showName ? (
        <Card className="space-y-3">
          <div>
            <FieldLabel htmlFor="store-name">名称</FieldLabel>
            <Input
              id="store-name"
              value={store.name}
              maxLength={64}
              required
              onChange={(e) => onChange({ ...store, name: e.target.value })}
            />
          </div>
        </Card>
      ) : null}

      <Card className="space-y-3">
        <h2 className="font-semibold">位置</h2>
        <div>
          <FieldLabel htmlFor="store-address">地址</FieldLabel>
          <Input
            id="store-address"
            value={store.address}
            maxLength={200}
            onChange={(e) => onChange({ ...store, address: e.target.value })}
          />
        </div>
        <div>
          <FieldLabel htmlFor="store-short">短地址</FieldLabel>
          <Input
            id="store-short"
            value={store.address_short}
            maxLength={32}
            onChange={(e) => onChange({ ...store, address_short: e.target.value })}
          />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <FieldLabel htmlFor="store-lat">纬度</FieldLabel>
            <Input
              id="store-lat"
              type="number"
              step="any"
              value={store.latitude}
              onChange={(e) => onChange({ ...store, latitude: Number(e.target.value) || 0 })}
            />
          </div>
          <div>
            <FieldLabel htmlFor="store-lng">经度</FieldLabel>
            <Input
              id="store-lng"
              type="number"
              step="any"
              value={store.longitude}
              onChange={(e) => onChange({ ...store, longitude: Number(e.target.value) || 0 })}
            />
          </div>
        </div>
      </Card>

      <Card className="space-y-4">
        <h2 className="font-semibold">门与开门组合</h2>
        <p className="text-xs text-[var(--muted)]">直接配置点按 / 识别；两项都开时再选「或」或「与」</p>
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="space-y-3 rounded-lg border border-[var(--border)] p-3">
            <label className="flex items-center justify-between gap-3 text-sm">
              <span className="font-medium">大门</span>
              <Toggle checked={store.has_gate} onCheckedChange={(v) => onChange({ ...store, has_gate: v })} />
            </label>
            {store.has_gate ? (
              <>
                <label className="flex items-center justify-between gap-3 text-sm">
                  <span>点按</span>
                  <Toggle
                    checked={store.gate_tap !== false}
                    onCheckedChange={(v) => onChange({ ...store, gate_tap: v })}
                  />
                </label>
                <label className="flex items-center justify-between gap-3 text-sm">
                  <span>识别</span>
                  <Toggle
                    checked={!!store.gate_sense}
                    onCheckedChange={(v) => onChange({ ...store, gate_sense: v })}
                  />
                </label>
                {store.gate_tap !== false && store.gate_sense ? (
                  <label className="flex items-center justify-between gap-3 text-sm">
                    <span>关系</span>
                    <select
                      className="rounded-md border border-[var(--border)] bg-transparent px-2 py-1"
                      value={store.gate_op === 'and' ? 'and' : 'or'}
                      onChange={(e) =>
                        onChange({ ...store, gate_op: e.target.value === 'and' ? 'and' : 'or' })
                      }
                    >
                      <option value="or">或</option>
                      <option value="and">与</option>
                    </select>
                  </label>
                ) : null}
              </>
            ) : null}
          </div>
          <div className="space-y-3 rounded-lg border border-[var(--border)] p-3">
            <label className="flex items-center justify-between gap-3 text-sm">
              <span className="font-medium">里门</span>
              <Toggle checked={store.has_inner} onCheckedChange={(v) => onChange({ ...store, has_inner: v })} />
            </label>
            {store.has_inner ? (
              <>
                <label className="flex items-center justify-between gap-3 text-sm">
                  <span>点按</span>
                  <Toggle
                    checked={!!store.inner_tap}
                    onCheckedChange={(v) => onChange({ ...store, inner_tap: v })}
                  />
                </label>
                <label className="flex items-center justify-between gap-3 text-sm">
                  <span>识别</span>
                  <Toggle
                    checked={store.inner_sense !== false}
                    onCheckedChange={(v) => onChange({ ...store, inner_sense: v })}
                  />
                </label>
                {store.inner_tap && store.inner_sense !== false ? (
                  <label className="flex items-center justify-between gap-3 text-sm">
                    <span>关系</span>
                    <select
                      className="rounded-md border border-[var(--border)] bg-transparent px-2 py-1"
                      value={store.inner_op === 'and' ? 'and' : 'or'}
                      onChange={(e) =>
                        onChange({ ...store, inner_op: e.target.value === 'and' ? 'and' : 'or' })
                      }
                    >
                      <option value="or">或</option>
                      <option value="and">与</option>
                    </select>
                  </label>
                ) : null}
              </>
            ) : null}
          </div>
        </div>
      </Card>

      <Card className="space-y-3">
        <h2 className="font-semibold">Wi-Fi</h2>
        <div>
          <FieldLabel htmlFor="store-ssid">名称</FieldLabel>
          <Input
            id="store-ssid"
            value={store.wifi_ssid}
            maxLength={64}
            onChange={(e) => onChange({ ...store, wifi_ssid: e.target.value })}
          />
        </div>
        <div>
          <FieldLabel htmlFor="store-wifi-pass">密码</FieldLabel>
          <Input
            id="store-wifi-pass"
            value={store.wifi_password}
            maxLength={128}
            onChange={(e) => onChange({ ...store, wifi_password: e.target.value })}
          />
          <p className="mt-1 text-xs text-[var(--muted)]">会下发到教室现场</p>
        </div>
        <label className="flex items-center justify-between gap-3 text-sm">
          <span>允许一键连接</span>
          <Toggle
            checked={store.wifi_connect_enabled}
            onCheckedChange={(v) => onChange({ ...store, wifi_connect_enabled: v })}
          />
        </label>
      </Card>

      <Card className="space-y-3">
        <h2 className="font-semibold">客服</h2>
        <div>
          <FieldLabel htmlFor="store-qr">客服二维码</FieldLabel>
          <Input
            id="store-qr"
            value={store.service_qr_url}
            maxLength={512}
            placeholder="/uploads/..."
            onChange={(e) => onChange({ ...store, service_qr_url: e.target.value })}
          />
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <input
              type="file"
              accept="image/*"
              className="text-sm"
              disabled={uploading}
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) void onQr(file)
              }}
            />
            {uploading ? <span className="text-xs text-[var(--muted)]">上传中…</span> : null}
            {store.service_qr_url ? (
              <img src={store.service_qr_url} alt="客服二维码" className="h-20 w-20 rounded border object-contain" />
            ) : null}
          </div>
        </div>
        <PhoneListEditor
          value={store.service_phones}
          onChange={(service_phones) => onChange({ ...store, service_phones })}
        />
        <div>
          <FieldLabel htmlFor="store-emergency">紧急电话</FieldLabel>
          <Input
            id="store-emergency"
            value={store.emergency_phone}
            maxLength={32}
            onChange={(e) => onChange({ ...store, emergency_phone: e.target.value })}
          />
        </div>
      </Card>

      <Card className="space-y-3">
        <h2 className="font-semibold">其他</h2>
        <label className="flex items-center justify-between gap-3 text-sm">
          <span>打印凭证</span>
          <Toggle
            checked={store.printer_enabled}
            onCheckedChange={(v) => onChange({ ...store, printer_enabled: v })}
          />
        </label>
      </Card>

      {showHmac ? (
        <Card className="space-y-3">
          <h2 className="font-semibold">HMAC</h2>
          <div>
            <FieldLabel htmlFor="store-hmac">密钥</FieldLabel>
            <Input
              id="store-hmac"
              type="password"
              autoComplete="new-password"
              value={hmac}
              placeholder={store.has_hmac_secret ? '已配置，留空不改' : '留空使用全局密钥'}
              onChange={(e) => onHmac?.(e.target.value)}
            />
            <p className="mt-1 text-xs text-[var(--muted)]">留空不修改</p>
          </div>
        </Card>
      ) : null}
    </div>
  )
}
