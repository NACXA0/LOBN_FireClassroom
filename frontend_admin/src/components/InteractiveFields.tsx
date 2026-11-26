import { Plus, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Button, FieldLabel, Input } from '@/components/ui'
import { cn } from '@/lib/utils'

const PHONE_RE = /^1\d{10}$|^0\d{2,3}-?\d{7,8}$|^\d{3,4}-?\d{7,8}$/

export function DurationChips({
  value,
  onChange,
  presets = [30, 60, 90, 120, 180],
}: {
  value: string
  onChange: (next: string) => void
  presets?: number[]
}) {
  const selected = useMemo(() => {
    return value
      .split(',')
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isFinite(n) && n > 0)
  }, [value])

  const [custom, setCustom] = useState('')
  const [error, setError] = useState('')

  function commit(next: number[]) {
    const uniq = [...new Set(next)].sort((a, b) => a - b)
    onChange(uniq.join(','))
  }

  function toggle(n: number) {
    if (selected.includes(n)) commit(selected.filter((x) => x !== n))
    else commit([...selected, n])
  }

  function addCustom() {
    const n = Number(custom.trim())
    if (!Number.isInteger(n) || n < 5 || n > 24 * 60) {
      setError('请输入 5–1440 的整数分钟')
      return
    }
    setError('')
    setCustom('')
    commit([...selected, n])
  }

  return (
    <div className="space-y-2">
      <FieldLabel>可选时长</FieldLabel>
      <div className="flex flex-wrap gap-2">
        {presets.map((n) => (
          <button
            key={n}
            type="button"
            onClick={() => toggle(n)}
            className={cn(
              'rounded-lg border px-3 py-1.5 text-sm transition',
              selected.includes(n)
                ? 'border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]'
                : 'border-[var(--border)] bg-white text-[var(--muted)] hover:border-[var(--primary)]/40',
            )}
          >
            {n} 分
          </button>
        ))}
        {selected
          .filter((n) => !presets.includes(n))
          .map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => toggle(n)}
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--primary)] bg-[var(--primary-soft)] px-3 py-1.5 text-sm text-[var(--primary)]"
            >
              {n} 分
              <X size={12} />
            </button>
          ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Input
          className="w-28"
          inputMode="numeric"
          placeholder="自定义"
          value={custom}
          onChange={(e) => setCustom(e.target.value.replace(/[^\d]/g, ''))}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              addCustom()
            }
          }}
        />
        <Button type="button" variant="outline" onClick={addCustom}>
          <Plus size={14} />
          添加
        </Button>
      </div>
      {error ? <p className="text-xs text-red-600">{error}</p> : null}
      {!selected.length ? <p className="text-xs text-amber-700">至少选择一个时长</p> : null}
    </div>
  )
}

type PhoneRow = { label: string; phone: string }

export function parsePhonesJson(raw: string): PhoneRow[] {
  try {
    const arr = JSON.parse(raw || '[]') as PhoneRow[]
    if (!Array.isArray(arr)) return []
    return arr.map((p) => ({ label: (p.label || '客服').trim(), phone: (p.phone || '').trim() })).filter((p) => p.phone)
  } catch {
    return []
  }
}

export function PhoneListEditor({
  value,
  onChange,
}: {
  value: string
  onChange: (json: string) => void
}) {
  const rows = parsePhonesJson(value)
  const [label, setLabel] = useState('客服')
  const [phone, setPhone] = useState('')
  const [error, setError] = useState('')

  function commit(next: PhoneRow[]) {
    onChange(JSON.stringify(next))
  }

  function add() {
    const p = phone.trim()
    const l = (label || '客服').trim()
    if (!PHONE_RE.test(p.replace(/\s/g, ''))) {
      setError('请输入有效电话号码')
      return
    }
    setError('')
    commit([...rows, { label: l, phone: p }])
    setPhone('')
    setLabel('客服')
  }

  return (
    <div className="space-y-3">
      <FieldLabel>客服电话</FieldLabel>
      <ul className="space-y-2">
        {rows.map((row, i) => (
          <li
            key={`${row.phone}-${i}`}
            className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm"
          >
            <span>
              <span className="font-medium">{row.label}</span>
              <span className="ml-2 text-[var(--muted)]">{row.phone}</span>
            </span>
            <button
              type="button"
              className="rounded p-1 text-[var(--muted)] hover:bg-black/5 hover:text-red-600"
              onClick={() => commit(rows.filter((_, j) => j !== i))}
              aria-label="删除"
            >
              <X size={14} />
            </button>
          </li>
        ))}
        {!rows.length ? <li className="text-sm text-[var(--muted)]">暂无电话</li> : null}
      </ul>
      <div className="grid gap-2 sm:grid-cols-[8rem_1fr_auto]">
        <Input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="标签" maxLength={16} />
        <Input
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          placeholder="手机或固话"
          inputMode="tel"
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              add()
            }
          }}
        />
        <Button type="button" variant="outline" onClick={add}>
          <Plus size={14} />
          添加
        </Button>
      </div>
      {error ? <p className="text-xs text-red-600">{error}</p> : null}
    </div>
  )
}

export type GuideSection = {
  title: string
  body: string
  image_url: string
  latitude: number
  longitude: number
  location_name: string
}

export function parseGuideJson(raw: string): GuideSection[] {
  try {
    const arr = JSON.parse(raw || '[]') as GuideSection[]
    if (!Array.isArray(arr)) return []
    return arr.map((g) => ({
      title: g.title || '',
      body: g.body || '',
      image_url: g.image_url || '',
      latitude: Number(g.latitude) || 0,
      longitude: Number(g.longitude) || 0,
      location_name: g.location_name || '',
    }))
  } catch {
    return []
  }
}

export function GuideSectionsEditor({
  value,
  onChange,
}: {
  value: string
  onChange: (json: string) => void
}) {
  const sections = parseGuideJson(value)

  function commit(next: GuideSection[]) {
    onChange(JSON.stringify(next.filter((g) => g.title.trim())))
  }

  function update(i: number, patch: Partial<GuideSection>) {
    commit(sections.map((g, j) => (j === i ? { ...g, ...patch } : g)))
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <FieldLabel>到店指引</FieldLabel>
        <Button
          type="button"
          variant="outline"
          onClick={() =>
            commit([
              ...sections,
              { title: '新指引', body: '', image_url: '', latitude: 0, longitude: 0, location_name: '' },
            ])
          }
        >
          <Plus size={14} />
          添加区块
        </Button>
      </div>
      {sections.map((g, i) => (
        <div key={i} className="space-y-2 rounded-xl border border-[var(--border)] bg-white p-3">
          <div className="flex items-center justify-between gap-2">
            <Input
              value={g.title}
              onChange={(e) => update(i, { title: e.target.value })}
              placeholder="标题"
            />
            <button
              type="button"
              className="rounded p-1.5 text-[var(--muted)] hover:bg-black/5 hover:text-red-600"
              onClick={() => commit(sections.filter((_, j) => j !== i))}
              aria-label="删除区块"
            >
              <X size={14} />
            </button>
          </div>
          <textarea
            className="min-h-20 w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm outline-none focus:border-[var(--primary)] focus:ring-2 focus:ring-[var(--ring)]"
            value={g.body}
            onChange={(e) => update(i, { body: e.target.value })}
            placeholder="正文"
          />
          <div className="grid gap-2 sm:grid-cols-2">
            <Input
              value={g.image_url}
              onChange={(e) => update(i, { image_url: e.target.value })}
              placeholder="图片 URL"
            />
            <Input
              value={g.location_name}
              onChange={(e) => update(i, { location_name: e.target.value })}
              placeholder="地点名称"
            />
            <Input
              type="number"
              step="any"
              value={g.latitude || ''}
              onChange={(e) => update(i, { latitude: Number(e.target.value) || 0 })}
              placeholder="纬度"
            />
            <Input
              type="number"
              step="any"
              value={g.longitude || ''}
              onChange={(e) => update(i, { longitude: Number(e.target.value) || 0 })}
              placeholder="经度"
            />
          </div>
        </div>
      ))}
      {!sections.length ? <p className="text-sm text-[var(--muted)]">还没有指引区块</p> : null}
    </div>
  )
}

export function MonthDayPicker({
  value,
  onChange,
}: {
  value: string
  onChange: (md: string) => void
}) {
  const [m, d] = (value || '').split('-')
  const month = Number(m) || 1
  const day = Number(d) || 1
  const maxDay = new Date(2024, month, 0).getDate()

  function setMonth(next: number) {
    const md = Math.min(day, new Date(2024, next, 0).getDate())
    onChange(`${String(next).padStart(2, '0')}-${String(md).padStart(2, '0')}`)
  }

  function setDay(next: number) {
    onChange(`${String(month).padStart(2, '0')}-${String(next).padStart(2, '0')}`)
  }

  return (
    <div className="space-y-2">
      <FieldLabel>每年日期</FieldLabel>
      <div className="flex flex-wrap items-center gap-2">
        <select
          className="rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={month}
          onChange={(e) => setMonth(Number(e.target.value))}
        >
          {Array.from({ length: 12 }, (_, i) => i + 1).map((n) => (
            <option key={n} value={n}>
              {n} 月
            </option>
          ))}
        </select>
        <select
          className="rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm"
          value={Math.min(day, maxDay)}
          onChange={(e) => setDay(Number(e.target.value))}
        >
          {Array.from({ length: maxDay }, (_, i) => i + 1).map((n) => (
            <option key={n} value={n}>
              {n} 日
            </option>
          ))}
        </select>
        <span className="text-sm text-[var(--muted)]">每年 {String(month).padStart(2, '0')}-{String(Math.min(day, maxDay)).padStart(2, '0')}</span>
      </div>
    </div>
  )
}

export type QuizDraft = {
  kind: 'single' | 'judge'
  stem: string
  options: string[]
  answer: number
}

export function QuizQuestionBuilder({
  onImport,
  busy,
}: {
  onImport: (csv: string) => Promise<void>
  busy?: boolean
}) {
  const [items, setItems] = useState<QuizDraft[]>([
    { kind: 'single', stem: '', options: ['', '', ''], answer: 0 },
  ])
  const [error, setError] = useState('')

  function update(i: number, patch: Partial<QuizDraft>) {
    setItems((prev) => prev.map((q, j) => (j === i ? { ...q, ...patch } : q)))
  }

  async function submit() {
    for (const q of items) {
      if (!q.stem.trim()) {
        setError('题干不能为空')
        return
      }
      if (q.kind === 'single') {
        const opts = q.options.map((o) => o.trim()).filter(Boolean)
        if (opts.length < 2) {
          setError('单选题至少两个选项')
          return
        }
        if (q.answer < 0 || q.answer >= opts.length) {
          setError('请选择正确答案')
          return
        }
      }
    }
    setError('')
    const lines = ['kind,stem,options,answer']
    for (const q of items) {
      if (q.kind === 'judge') {
        lines.push(`judge,${escapeCsv(q.stem)},,${q.answer}`)
      } else {
        const opts = q.options.map((o) => o.trim()).filter(Boolean)
        lines.push(`single,${escapeCsv(q.stem)},${escapeCsv(opts.join('|'))},${q.answer}`)
      }
    }
    await onImport(lines.join('\n'))
  }

  return (
    <div className="space-y-3">
      {items.map((q, i) => (
        <div key={i} className="space-y-2 rounded-xl border border-[var(--border)] p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex gap-1">
              {(['single', 'judge'] as const).map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => update(i, { kind: k, answer: 0, options: k === 'single' ? q.options.length ? q.options : ['', ''] : [] })}
                  className={cn(
                    'rounded-lg border px-2.5 py-1 text-xs',
                    q.kind === k
                      ? 'border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]'
                      : 'border-[var(--border)] text-[var(--muted)]',
                  )}
                >
                  {k === 'single' ? '单选' : '判断'}
                </button>
              ))}
            </div>
            {items.length > 1 ? (
              <button type="button" className="text-[var(--muted)] hover:text-red-600" onClick={() => setItems((p) => p.filter((_, j) => j !== i))}>
                <X size={14} />
              </button>
            ) : null}
          </div>
          <Input value={q.stem} onChange={(e) => update(i, { stem: e.target.value })} placeholder="题干" />
          {q.kind === 'single' ? (
            <div className="space-y-2">
              {q.options.map((opt, oi) => (
                <label key={oi} className="flex items-center gap-2">
                  <input
                    type="radio"
                    name={`ans-${i}`}
                    checked={q.answer === oi}
                    onChange={() => update(i, { answer: oi })}
                  />
                  <Input
                    value={opt}
                    onChange={(e) => {
                      const options = [...q.options]
                      options[oi] = e.target.value
                      update(i, { options })
                    }}
                    placeholder={`选项 ${oi + 1}`}
                  />
                  {q.options.length > 2 ? (
                    <button
                      type="button"
                      className="text-[var(--muted)] hover:text-red-600"
                      onClick={() => {
                        const options = q.options.filter((_, j) => j !== oi)
                        update(i, { options, answer: Math.min(q.answer, options.length - 1) })
                      }}
                    >
                      <X size={14} />
                    </button>
                  ) : null}
                </label>
              ))}
              <Button
                type="button"
                variant="ghost"
                onClick={() => update(i, { options: [...q.options, ''] })}
              >
                <Plus size={14} />
                选项
              </Button>
            </div>
          ) : (
            <div className="flex gap-2">
              {[
                { v: 0, label: '正确' },
                { v: 1, label: '错误' },
              ].map((opt) => (
                <button
                  key={opt.v}
                  type="button"
                  onClick={() => update(i, { answer: opt.v })}
                  className={cn(
                    'rounded-lg border px-3 py-1.5 text-sm',
                    q.answer === opt.v
                      ? 'border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]'
                      : 'border-[var(--border)]',
                  )}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          )}
        </div>
      ))}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={() => setItems((p) => [...p, { kind: 'single', stem: '', options: ['', ''], answer: 0 }])}
        >
          <Plus size={14} />
          再加一题
        </Button>
        <Button type="button" disabled={busy} onClick={() => void submit()}>
          {busy ? '导入中…' : `导入 ${items.length} 题`}
        </Button>
      </div>
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
    </div>
  )
}

function escapeCsv(s: string) {
  if (/[",\n]/.test(s)) return `"${s.replace(/"/g, '""')}"`
  return s
}
