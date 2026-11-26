import { Card, FieldLabel, Input } from '@/components/ui'
import { ToggleRow } from '@/pages/settings/fields'
import type { Settings, SettingsPatch } from '@/pages/settings/types'

export function AccessTab({ s, patch }: { s: Settings; patch: SettingsPatch }) {
  return (
    <Card className="space-y-4">
      <ToggleRow
        label="小程序按钮开门"
        hint="有效授权窗口内点击即可请求开里门"
        checked={s.button_open_enabled}
        onChange={(v) => patch({ button_open_enabled: v })}
      />
      <ToggleRow
        label="人脸自动开门"
        hint="识别到已录入人脸且有有效授权时自动脉冲"
        checked={s.face_auto_open}
        onChange={(v) => patch({ face_auto_open: v })}
      />
      <ToggleRow
        label="必须录入人脸才能按钮开门"
        hint="关闭时人脸仅为便利项"
        checked={s.require_face_to_open}
        onChange={(v) => patch({ require_face_to_open: v })}
      />
      <div>
        <FieldLabel>提前开门（秒）</FieldLabel>
        <Input
          type="number"
          min={0}
          max={7200}
          value={s.grant_window_lead_sec}
          onChange={(e) => patch({ grant_window_lead_sec: Number(e.target.value) || 0 })}
        />
      </div>
    </Card>
  )
}
