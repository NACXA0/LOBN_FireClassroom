import { Card, FieldLabel, Input } from '@/components/ui'
import type { Settings, SettingsPatch } from '@/pages/settings/types'

const WEEKDAYS = [
  { bit: 0, label: '一' },
  { bit: 1, label: '二' },
  { bit: 2, label: '三' },
  { bit: 3, label: '四' },
  { bit: 4, label: '五' },
  { bit: 5, label: '六' },
  { bit: 6, label: '日' },
]

function minutesToHm(m: number) {
  const h = Math.floor(m / 60)
  const min = m % 60
  return `${String(h).padStart(2, '0')}:${String(min).padStart(2, '0')}`
}

function hmToMinutes(v: string) {
  const [h, m] = v.split(':').map(Number)
  if (Number.isNaN(h) || Number.isNaN(m)) return 0
  return Math.min(1440, Math.max(0, h * 60 + m))
}

export function AvailabilityTab({ s, patch }: { s: Settings; patch: SettingsPatch }) {
  return (
    <Card className="space-y-4">
      <div>
        <FieldLabel>开放星期</FieldLabel>
        <div className="flex flex-wrap gap-2">
          {WEEKDAYS.map((d) => {
            const on = Boolean(s.weekday_mask & (1 << d.bit))
            return (
              <button
                key={d.bit}
                type="button"
                className={`h-10 w-10 rounded-full text-sm transition ${
                  on ? 'bg-[var(--primary)] text-white' : 'bg-slate-100 text-[var(--muted)]'
                }`}
                onClick={() =>
                  patch({
                    weekday_mask: on ? s.weekday_mask & ~(1 << d.bit) : s.weekday_mask | (1 << d.bit),
                  })
                }
              >
                {d.label}
              </button>
            )
          })}
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <FieldLabel>每日开始</FieldLabel>
          <Input
            type="time"
            value={minutesToHm(s.open_minute_start)}
            onChange={(e) => patch({ open_minute_start: hmToMinutes(e.target.value) })}
          />
        </div>
        <div>
          <FieldLabel>每日结束</FieldLabel>
          <Input
            type="time"
            value={s.open_minute_end >= 1440 ? '23:59' : minutesToHm(s.open_minute_end)}
            onChange={(e) => {
              const m = hmToMinutes(e.target.value)
              patch({ open_minute_end: m === 23 * 60 + 59 ? 1440 : m })
            }}
          />
        </div>
      </div>
    </Card>
  )
}
