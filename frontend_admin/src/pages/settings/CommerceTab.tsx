import { Card, FieldLabel, Input } from '@/components/ui'
import { NumField, ToggleRow } from '@/pages/settings/fields'
import type { Settings, SettingsPatch } from '@/pages/settings/types'

export function CommerceTab({ s, patch }: { s: Settings; patch: SettingsPatch }) {
  return (
    <Card className="space-y-4">
      <ToggleRow
        label="自动退款"
        hint="符合规则时自动批准退款"
        checked={!!s.refund_auto_enabled}
        onChange={(v) => patch({ refund_auto_enabled: v })}
      />
      <NumField
        label="退款手续费（%）"
        value={s.refund_fee_percent ?? 0}
        onChange={(v) => patch({ refund_fee_percent: v })}
      />
      <div>
        <FieldLabel>支付模拟（只读）</FieldLabel>
        <Input value={s.pay_simulate ? '开启' : '关闭'} readOnly disabled />
        <p className="mt-1 text-xs text-[var(--muted)]">由服务端环境决定，不可在此修改。</p>
      </div>
      <div>
        <FieldLabel>微信支付已配置（只读）</FieldLabel>
        <Input value={s.pay_configured ? '已配置' : '未配置'} readOnly disabled />
      </div>
    </Card>
  )
}
