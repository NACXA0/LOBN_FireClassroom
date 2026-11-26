import { Card, FieldLabel, Input } from '@/components/ui'
import type { Settings, SettingsPatch } from '@/pages/settings/types'

export function BrandTab({ s, patch }: { s: Settings; patch: SettingsPatch }) {
  return (
    <Card className="space-y-4">
      <div>
        <FieldLabel>显示名称</FieldLabel>
        <Input value={s.display_name} onChange={(e) => patch({ display_name: e.target.value })} />
      </div>
      <div>
        <FieldLabel>欢迎语</FieldLabel>
        <Input value={s.welcome_message} onChange={(e) => patch({ welcome_message: e.target.value })} />
      </div>
      <div>
        <FieldLabel>紧急电话</FieldLabel>
        <Input
          value={s.emergency_phone || ''}
          onChange={(e) => patch({ emergency_phone: e.target.value })}
          placeholder="门店电话"
        />
      </div>
      <div>
        <FieldLabel>发票抬头</FieldLabel>
        <Input value={s.invoice_title} onChange={(e) => patch({ invoice_title: e.target.value })} />
      </div>
      <div>
        <FieldLabel>税号</FieldLabel>
        <Input value={s.invoice_tax_no} onChange={(e) => patch({ invoice_tax_no: e.target.value })} />
      </div>
    </Card>
  )
}
