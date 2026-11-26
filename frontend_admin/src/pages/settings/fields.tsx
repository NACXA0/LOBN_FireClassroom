import { FieldLabel, Input, Toggle } from '@/components/ui'

export function ToggleRow({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string
  hint?: string
  checked: boolean
  onChange: (v: boolean) => void
}) {
  return (
    <label className="flex items-center justify-between gap-4 text-sm">
      <span>
        {label}
        {hint ? <span className="mt-0.5 block text-[var(--muted)]">{hint}</span> : null}
      </span>
      <Toggle checked={checked} onCheckedChange={onChange} />
    </label>
  )
}

export function NumField({
  label,
  value,
  onChange,
}: {
  label: string
  value: number
  onChange: (v: number) => void
}) {
  return (
    <div>
      <FieldLabel>{label}</FieldLabel>
      <Input type="number" value={value} onChange={(e) => onChange(Number(e.target.value) || 0)} />
    </div>
  )
}
