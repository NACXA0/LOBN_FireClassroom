import { useState } from 'react'
import { Button, FieldLabel, Input, Modal } from '@/components/ui'

/** 敏感操作二次确认：需输入确认词（默认「确认」）。 */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmWord = '确认',
  confirmLabel = '继续',
  danger = true,
  busy = false,
  onConfirm,
}: {
  open: boolean
  onOpenChange: (v: boolean) => void
  title: string
  description?: string
  confirmWord?: string
  confirmLabel?: string
  danger?: boolean
  busy?: boolean
  onConfirm: () => void | Promise<void>
}) {
  const [typed, setTyped] = useState('')
  const ok = typed.trim() === confirmWord

  return (
    <Modal
      open={open}
      onOpenChange={(v) => {
        if (!v) setTyped('')
        onOpenChange(v)
      }}
      title={title}
    >
      <div className="space-y-3">
        {description ? <p className="text-sm text-[var(--muted)]">{description}</p> : null}
        <div>
          <FieldLabel>请输入「{confirmWord}」以继续</FieldLabel>
          <Input
            value={typed}
            autoComplete="off"
            onChange={(e) => setTyped(e.target.value)}
            placeholder={confirmWord}
          />
        </div>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button
            type="button"
            variant={danger ? 'danger' : 'default'}
            disabled={!ok || busy}
            onClick={() => void onConfirm()}
          >
            {busy ? '处理中…' : confirmLabel}
          </Button>
        </div>
      </div>
    </Modal>
  )
}
