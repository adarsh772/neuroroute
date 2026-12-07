import type { Budget } from '@/api/types'
import { Card, SectionHeader, Slider, Switch } from '@/components/ui/primitives'
import { DEFAULT_BUDGET } from '@/lib/constants'
import { formatMs, formatPercent, formatUsd } from '@/lib/format'

export function BudgetControls({
  enabled,
  onEnabledChange,
  budget,
  onBudgetChange,
}: {
  enabled: boolean
  onEnabledChange: (enabled: boolean) => void
  budget: Budget
  onBudgetChange: (budget: Budget) => void
}) {
  return (
    <Card className="p-4">
      <SectionHeader
        title="Execution budget"
        description="Caps enforced by the graph before it allows another escalation hop."
      />
      <div className="mt-3">
        <Switch
          checked={enabled}
          onChange={onEnabledChange}
          label="Override default budget"
          description={
            enabled
              ? 'Custom limits are sent with this request.'
              : 'The backend defaults are used.'
          }
        />
      </div>

      {enabled ? (
        <div className="mt-4 space-y-5">
          <Slider
            label="Max latency"
            value={budget.max_latency_ms}
            min={500}
            max={30_000}
            step={500}
            onChange={(value) => onBudgetChange({ ...budget, max_latency_ms: value })}
            displayValue={formatMs(budget.max_latency_ms)}
          />
          <Slider
            label="Max cost"
            value={budget.max_cost_usd}
            min={0}
            max={0.5}
            step={0.005}
            onChange={(value) => onBudgetChange({ ...budget, max_cost_usd: value })}
            displayValue={formatUsd(budget.max_cost_usd)}
          />
          <Slider
            label="Min confidence"
            value={budget.min_confidence}
            min={0}
            max={1}
            step={0.05}
            onChange={(value) => onBudgetChange({ ...budget, min_confidence: value })}
            displayValue={formatPercent(budget.min_confidence * 100)}
          />
        </div>
      ) : (
        <div className="mt-3 grid grid-cols-3 gap-2 rounded-lg border border-line bg-background/40 p-3 font-mono text-[10px] text-muted">
          <span>{formatMs(DEFAULT_BUDGET.max_latency_ms)}</span>
          <span>{formatUsd(DEFAULT_BUDGET.max_cost_usd)}</span>
          <span>{formatPercent(DEFAULT_BUDGET.min_confidence * 100)} conf.</span>
        </div>
      )}
    </Card>
  )
}
