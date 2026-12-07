import { FlaskConical, TriangleAlert } from 'lucide-react'

import type { BaselineMode } from '@/api/types'
import { Badge, Card, SectionHeader } from '@/components/ui/primitives'
import { BASELINE_META } from '@/lib/constants'
import { cn } from '@/lib/cn'

export function BaselineModeSelect({
  value,
  onChange,
  disabled = false,
}: {
  value: BaselineMode
  onChange: (value: BaselineMode) => void
  disabled?: boolean
}) {
  return (
    <Card className="p-4">
      <SectionHeader
        title="Baseline mode"
        description="Projected is free and deterministic. Measured opts into a real large-model call."
        actions={<FlaskConical className="size-4 text-muted" />}
      />
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        {(Object.keys(BASELINE_META) as BaselineMode[]).map((mode) => {
          const meta = BASELINE_META[mode]
          const selected = value === mode
          return (
            <button
              key={mode}
              type="button"
              disabled={disabled}
              onClick={() => onChange(mode)}
              className={cn(
                'rounded-lg border p-3 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-50',
                selected
                  ? 'border-accent/50 bg-accent/5 ring-1 ring-accent/20'
                  : 'border-line bg-background/30 hover:border-muted/40',
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-foreground">{meta.label}</span>
                {mode === 'measured' ? <Badge tone="warning">extra call</Badge> : null}
              </div>
              <p className="mt-1 text-[11px] leading-5 text-muted">{meta.description}</p>
            </button>
          )
        })}
      </div>
      {value === 'measured' ? (
        <p className="mt-3 flex items-start gap-2 rounded-lg border border-moderate/25 bg-moderate/5 p-2.5 text-[11px] leading-5 text-moderate">
          <TriangleAlert className="mt-0.5 size-3.5 shrink-0" />
          Measured mode makes one fixed-large model call per prompt. It can be slow and is
          cached by the backend for the configured TTL.
        </p>
      ) : null}
    </Card>
  )
}
