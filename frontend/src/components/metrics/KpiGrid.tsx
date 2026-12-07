import {
  Activity,
  Coins,
  Gauge,
  Layers3,
  Timer,
  TriangleAlert,
  Zap,
} from 'lucide-react'

import type { MetricsResponse } from '@/api/types'
import { MetricCard } from '@/components/ui/primitives'
import { formatMs, formatPercent, formatRatePercent, formatScore, formatTokens, formatUsd } from '@/lib/format'

export function KpiGrid({ metrics }: { metrics: MetricsResponse }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <MetricCard
        label="Total requests"
        value={metrics.total_requests.toLocaleString()}
        hint="Persisted traces in the selected window"
        icon={<Activity className="size-4" />}
        tone="accent"
      />
      <MetricCard
        label="Cost saved"
        value={formatUsd(metrics.cost_savings_usd)}
        hint={`${formatPercent(metrics.cost_savings_pct)} vs fixed-large`}
        icon={<Coins className="size-4" />}
        tone="easy"
      />
      <MetricCard
        label="Avg latency saved"
        value={formatMs(metrics.latency_savings_ms)}
        hint={`${formatPercent(metrics.latency_savings_pct)} · adaptive ${formatMs(metrics.avg_adaptive_latency_ms)}`}
        icon={<Timer className="size-4" />}
        tone="moderate"
      />
      <MetricCard
        label="Avg confidence"
        value={formatScore(metrics.avg_confidence)}
        hint={`escalation ${formatRatePercent(metrics.escalation_rate)} · degraded ${formatRatePercent(metrics.degraded_rate)}`}
        icon={<Gauge className="size-4" />}
        tone={metrics.avg_confidence >= 0.8 ? 'easy' : 'moderate'}
      />
      <MetricCard
        label="Adaptive cost"
        value={formatUsd(metrics.total_adaptive_cost_usd)}
        hint={`baseline ${formatUsd(metrics.total_baseline_cost_usd)}`}
        icon={<Zap className="size-4" />}
        tone="accent"
      />
      <MetricCard
        label="Total tokens"
        value={formatTokens(metrics.total_tokens)}
        hint="Across all persisted runs"
        icon={<Layers3 className="size-4" />}
        tone="neutral"
      />
      <MetricCard
        label="Escalation rate"
        value={formatRatePercent(metrics.escalation_rate)}
        hint="Requests that moved to a stronger tier"
        icon={<TriangleAlert className="size-4" />}
        tone={metrics.escalation_rate > 0.25 ? 'moderate' : 'neutral'}
      />
      <MetricCard
        label="Degraded rate"
        value={formatRatePercent(metrics.degraded_rate)}
        hint="Unsupported modality or verifier failure"
        icon={<TriangleAlert className="size-4" />}
        tone={metrics.degraded_rate > 0.1 ? 'highRisk' : 'neutral'}
      />
      <MetricCard
        label="Semantic cache"
        value={formatRatePercent(metrics.cache_hit_rate)}
        hint={`${metrics.cache_hits.toLocaleString()} hits · high-risk excluded`}
        icon={<Zap className="size-4" />}
        tone={metrics.cache_hit_rate > 0 ? 'easy' : 'neutral'}
      />
      <MetricCard
        label="Fallback events"
        value={metrics.fallback_events.toLocaleString()}
        hint="Provider/model failovers during execution"
        icon={<TriangleAlert className="size-4" />}
        tone={metrics.fallback_events > 0 ? 'moderate' : 'neutral'}
      />
    </div>
  )
}
