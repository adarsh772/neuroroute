import { SlidersHorizontal } from 'lucide-react'

import { Badge, Card, Select, SectionHeader } from '@/components/ui/primitives'
import {
  FORCE_PATHWAY_META,
  type ForcePathwayPreset,
} from '@/lib/constants'

export function ForcePathwaySelect({
  value,
  onChange,
}: {
  value: ForcePathwayPreset
  onChange: (value: ForcePathwayPreset) => void
}) {
  const selected = FORCE_PATHWAY_META[value]

  return (
    <Card className="p-4">
      <SectionHeader
        title="Routing override"
        description="Optional debug preset. Auto lets the complexity estimator choose."
        actions={<SlidersHorizontal className="size-4 text-muted" />}
      />
      <div className="mt-3">
        <Select
          value={value}
          onChange={(event) => onChange(event.target.value as ForcePathwayPreset)}
          aria-label="Force pathway preset"
        >
          {Object.entries(FORCE_PATHWAY_META).map(([key, meta]) => (
            <option key={key} value={key}>
              {meta.label} — {meta.description}
            </option>
          ))}
        </Select>
      </div>
      <div className="mt-3 rounded-lg border border-line bg-background/40 p-3">
        <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
          Backend force_pathway
        </p>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {selected.nodes ? (
            selected.nodes.map((node) => (
              <Badge key={node} tone="accent">
                {node}
              </Badge>
            ))
          ) : (
            <Badge tone="neutral">omitted → estimator decides</Badge>
          )}
        </div>
        <p className="mt-2 text-[11px] leading-5 text-muted">
          The backend automatically adds <span className="font-mono">estimator</span> and{' '}
          <span className="font-mono">confidence</span>. Large or high-risk runs add{' '}
          <span className="font-mono">verifier</span>.
        </p>
      </div>
    </Card>
  )
}
