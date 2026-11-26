import { Card, FieldLabel, Input } from '@/components/ui'
import { NumField, ToggleRow } from '@/pages/settings/fields'
import type { Settings, SettingsPatch } from '@/pages/settings/types'

export function NotifyTab({ s, patch }: { s: Settings; patch: SettingsPatch }) {
  return (
    <Card className="space-y-4">
      <NumField label="开课前提醒（分钟）" value={s.notify_before_minutes} onChange={(v) => patch({ notify_before_minutes: v })} />
      <ToggleRow
        label="预约变动企业微信通知"
        hint="创建、确认、取消时推送"
        checked={s.wecom_notify_bookings}
        onChange={(v) => patch({ wecom_notify_bookings: v })}
      />
      <div>
        <FieldLabel>企微机器人 Webhook</FieldLabel>
        <Input
          value={s.wecom_webhook || ''}
          onChange={(e) => patch({ wecom_webhook: e.target.value })}
          placeholder="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=..."
        />
      </div>
    </Card>
  )
}
