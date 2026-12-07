import { ArrowDownRight, Coins, Timer } from 'lucide-react'
import type { ReactNode } from 'react'

import type { MetricsResponse } from '@/api/types'
import { Badge, Card, ProgressBar, SectionHeader } from '@/components/ui/primitives'
import { formatMs, formatPercent, formatUsd } from '@/lib/format'

export function SavingsOverview({ metrics }: { metrics: MetricsResponse }) {
  const costMax = Math.max(metrics.total_adaptive_cost_usd, metrics.total_baseline_cost_usd, 0.000001)
  const latencyMax = Math.max(metrics.avg_adaptive_latency_ms, metrics.avg_baseline_latency_ms, 1)

  return (
    <Card className="p-4">
      <SectionHeader
        title="Savings overview"
        description="Cumulative adaptive cost and average latency against the fixed-large baseline."
        actions={
          <Badge tone="success">
            <ArrowDownRight className="size-3" />
            {formatPercent(metrics.cost_savings_pct)} cost
          </Badge>
        }
      />
      <div className="mt-4 space-y-4">
        <SavingsRow
          icon={<Coins className="size-4" />}
          label="Cost"
          adaptive={metrics.total_adaptive_cost_usd}
          baseline={metrics.total_baseline_cost_usd}
          max={costMax}
          adaptiveLabel={formatUsd(metrics.total_adaptive_cost_usd)}
          baselineLabel={formatUsd(metrics.total_baseline_cost_usd)}
          savedLabel={`${formatUsd(metrics.cost_savings_usd)} saved`}
        />
        <SavingsRow
          icon={<Timer className="size-4" />}
          label="Average latency"
          adaptive={metrics.avg_adaptive_latency_ms}
          baseline={metrics.avg_baseline_latency_ms}
          max={latencyMax}
          adaptiveLabel={formatMs(metrics.avg_adaptive_latency_ms)}
          baselineLabel={formatMs(metrics.avg_baseline_latency_ms)}
          savedLabel={`${formatMs(metrics.latency_savings_ms)} saved`}
        />
      </div>
    </Card>
  )
}

function SavingsRow({
  icon,
  label,
  adaptive,
  baseline,
  max,
  adaptiveLabel,
  baselineLabel,
  savedLabel,
}: {
  icon: ReactNode
  label: string
  adaptive: number
  baseline: number
  max: number
  adaptiveLabel: string
  baselineLabel: string
  savedLabel: string
}) {
  return (
    <div className="rounded-lg border border-line bg-background/40 p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-xs font-medium text-foreground">
          <span className="text-muted">{icon}</span>
          {label}
        </span>
        <span className="font-mono text-[10px] text-easy">{savedLabel}</span>
      </div>
      <div className="mt-3 space-y-2">
        <div>
          <div className="flex items-center justify-between text-[10px] text-muted">
            <span>Adaptive</span>
            <span className="font-mono text-muted-strong">{adaptiveLabel}</span>
          </div>
          <ProgressBar value={(adaptive / max) * 100} tone="accent" className="mt-1" />
        </div>
        <div>
          <div className="flex items-center justify-between text-[10px] text-muted">
            <span>Fixed large</span>
            <span className="font-mono text-muted-strong">{baselineLabel}</span>
          </div>
          <ProgressBar value={(baseline / max) * 100} tone="moderate" className="mt-1" />
        </div>
      </div>
    </div>
  )
}
