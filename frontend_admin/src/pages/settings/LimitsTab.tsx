import { DurationChips } from '@/components/InteractiveFields'
import { Card } from '@/components/ui'
import { NumField, ToggleRow } from '@/pages/settings/fields'
import type { Settings, SettingsPatch } from '@/pages/settings/types'

export function LimitsTab({ s, patch }: { s: Settings; patch: SettingsPatch }) {
  return (
    <Card className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <NumField label="时段粒度（分钟）" value={s.slot_minutes} onChange={(v) => patch({ slot_minutes: v })} />
        <NumField label="最少提前预约（分钟）" value={s.min_notice_minutes} onChange={(v) => patch({ min_notice_minutes: v })} />
        <NumField label="最多提前天数" value={s.max_advance_days} onChange={(v) => patch({ max_advance_days: v })} />
        <NumField label="场次缓冲（分钟）" value={s.buffer_minutes} onChange={(v) => patch({ buffer_minutes: v })} />
        <NumField label="每日预约上限（0=不限）" value={s.max_bookings_per_day} onChange={(v) => patch({ max_bookings_per_day: v })} />
        <NumField
          label="取消最少提前（分钟）"
          value={s.cancel_min_notice_minutes}
          onChange={(v) => patch({ cancel_min_notice_minutes: v })}
        />
        <NumField
          label="默认排班容量"
          value={s.default_shift_capacity ?? 12}
          onChange={(v) => patch({ default_shift_capacity: v })}
        />
        <NumField
          label="未确认占座（秒）"
          value={s.pending_confirm_ttl_sec ?? 900}
          onChange={(v) => patch({ pending_confirm_ttl_sec: v })}
        />
      </div>
      <DurationChips value={s.allowed_durations} onChange={(v) => patch({ allowed_durations: v })} />
      <ToggleRow
        label="预约需店员确认"
        hint="开启后新单进入待确认；超时自动取消并释放席位"
        checked={s.booking_requires_confirm}
        onChange={(v) => patch({ booking_requires_confirm: v })}
      />
    </Card>
  )
}
