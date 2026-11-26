import { GuideSectionsEditor } from '@/components/InteractiveFields'
import { Card } from '@/components/ui'
import { NumField, ToggleRow } from '@/pages/settings/fields'
import type { Settings, SettingsPatch } from '@/pages/settings/types'

export function ClassroomTab({ s, patch }: { s: Settings; patch: SettingsPatch }) {
  return (
    <Card className="space-y-4">
      <ToggleRow label="学习排行" hint="按到场分钟" checked={s.rank_enabled} onChange={(v) => patch({ rank_enabled: v })} />
      <ToggleRow label="积分" hint="只展示不抵扣" checked={s.points_enabled} onChange={(v) => patch({ points_enabled: v })} />
      <NumField label="每小时积分" value={s.points_per_hour ?? 1} onChange={(v) => patch({ points_per_hour: v })} />
      <GuideSectionsEditor value={s.guide_body} onChange={(guide_body) => patch({ guide_body })} />
    </Card>
  )
}
