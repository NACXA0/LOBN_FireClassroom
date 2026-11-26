import { cn } from '@/lib/utils'

export type GanttShift = {
  id: number
  teacher_id: number
  start_ts: number
  end_ts: number
  capacity: number
  remaining?: number
}

export type GanttRow = { id: number; name: string }

const WEEKDAY = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

export function startOfWeek(d: Date) {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  const day = x.getDay()
  const diff = day === 0 ? -6 : 1 - day
  x.setDate(x.getDate() + diff)
  return x
}

export function addDays(d: Date, n: number) {
  const x = new Date(d)
  x.setDate(x.getDate() + n)
  return x
}

export function weekDays(start: Date) {
  return Array.from({ length: 7 }, (_, i) => addDays(start, i))
}

function dayStart(day: Date) {
  return new Date(day.getFullYear(), day.getMonth(), day.getDate()).getTime() / 1000
}

function hm(ts: number) {
  const d = new Date(ts * 1000)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

export function ShiftWeek<T extends GanttShift>({
  rows,
  days,
  shifts,
  onEmpty,
  onShift,
}: {
  rows: GanttRow[]
  days: Date[]
  shifts: T[]
  onEmpty?: (teacherId: number, day: Date) => void
  onShift?: (shift: T) => void
}) {
  return (
    <div className="overflow-x-auto">
      <div
        className="grid min-w-[760px]"
        style={{ gridTemplateColumns: '8.5rem repeat(7, minmax(0, 1fr))' }}
      >
        <div className="sticky left-0 z-10 bg-white" />
        {days.map((day) => (
          <div key={day.getTime()} className="px-1 pb-2 text-center text-xs text-[var(--muted)]">
            <div>{WEEKDAY[day.getDay()]}</div>
            <div>
              {day.getMonth() + 1}/{day.getDate()}
            </div>
          </div>
        ))}
        {rows.map((row) => (
          <div key={row.id} className="contents">
            <div className="sticky left-0 z-10 flex items-center border-t border-[var(--border)] bg-white pr-2 text-sm">
              <span className="truncate">{row.name}</span>
            </div>
            {days.map((day) => {
              const start = dayStart(day)
              const end = start + 86400
              const bars = shifts.filter(
                (s) => s.teacher_id === row.id && s.end_ts > start && s.start_ts < end,
              )
              return (
                <div
                  key={`${row.id}-${day.getTime()}`}
                  className={cn(
                    'relative border-t border-l border-[var(--border)] bg-[var(--bg)]/50',
                    onEmpty && 'cursor-pointer hover:bg-[var(--primary-soft)]/60',
                  )}
                  style={{ minHeight: Math.max(56, bars.length * 20 + 8) }}
                  onClick={onEmpty ? () => onEmpty(row.id, day) : undefined}
                >
                  {bars.map((s, i) => {
                    const left = Math.max(0, (s.start_ts - start) / 86400) * 100
                    const right = Math.min(1, (s.end_ts - start) / 86400) * 100
                    const full = s.remaining === 0
                    return (
                      <button
                        key={s.id}
                        type="button"
                        className={cn(
                          'absolute z-10 overflow-hidden rounded px-1 text-left text-[10px] leading-4 text-white',
                          full ? 'bg-[var(--accent)]' : 'bg-[var(--primary)]',
                          onShift ? 'cursor-pointer' : 'pointer-events-none',
                        )}
                        style={{
                          top: 4 + i * 20,
                          height: 16,
                          left: `${left}%`,
                          width: `${Math.max(right - left, 6)}%`,
                        }}
                        title={`${hm(s.start_ts)}–${hm(s.end_ts)} · 容量 ${s.capacity}`}
                        onClick={
                          onShift
                            ? (e) => {
                                e.stopPropagation()
                                onShift(s)
                              }
                            : undefined
                        }
                      >
                        {hm(s.start_ts)}
                      </button>
                    )
                  })}
                </div>
              )
            })}
          </div>
        ))}
      </div>
    </div>
  )
}
