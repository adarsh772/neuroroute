import {
  ArrowDownRight,
  CheckCircle2,
  Coins,
  ShieldAlert,
  Target,
  Timer,
  TrendingUp,
} from 'lucide-react'

import type { BenchmarkRunResponse } from '@/api/types'
import { MetricCard } from '@/components/ui/primitives'
import { formatMs, formatPercent, formatUsd } from '@/lib/format'

export function BenchmarkSummaryCards({ result }: { result: BenchmarkRunResponse }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <MetricCard
        label="Fixed-large cost"
        value={formatUsd(result.fixed_total_cost_usd)}
        hint={`${result.dataset_size} prompts · ${result.baseline_mode} baseline`}
        icon={<Coins className="size-4" />}
        tone="neutral"
      />
      <MetricCard
        label="Adaptive cost"
        value={formatUsd(result.adaptive_total_cost_usd)}
        hint={`${formatUsd(result.cost_savings_usd)} saved`}
        icon={<Coins className="size-4" />}
        tone="accent"
      />
      <MetricCard
        label="Cost savings"
        value={formatPercent(result.cost_savings_pct)}
        hint={`${formatUsd(result.cost_savings_usd)} across the suite`}
        icon={<ArrowDownRight className="size-4" />}
        tone="easy"
      />
      <MetricCard
        label="Fixed avg latency"
        value={formatMs(result.fixed_avg_latency_ms)}
        hint="Large-model baseline average"
        icon={<Timer className="size-4" />}
        tone="neutral"
      />
      <MetricCard
        label="Adaptive avg latency"
        value={formatMs(result.adaptive_avg_latency_ms)}
        hint={result.measured ? 'measured' : 'projected'}
        icon={<Timer className="size-4" />}
        tone="moderate"
      />
      <MetricCard
        label="Latency savings"
        value={formatMs(result.latency_savings_ms)}
        hint={`${formatPercent(result.latency_savings_pct)} · adaptive ${formatMs(result.adaptive_avg_latency_ms)}`}
        icon={<Timer className="size-4" />}
        tone="moderate"
      />
      <MetricCard
        label="Adaptive accuracy"
        value={formatPercent(result.adaptive_accuracy_pct)}
        hint={result.judge_available !== undefined ? (result.judge_available ? 'judge scored' : 'keyword only') : 'measured'}
        icon={<Target className="size-4" />}
        tone={result.adaptive_accuracy_pct >= 80 ? 'easy' : 'moderate'}
      />
      <MetricCard
        label="Fixed-large accuracy"
        value={formatPercent(result.fixed_large_accuracy_pct)}
        hint="Baseline accuracy arm"
        icon={<Target className="size-4" />}
        tone="neutral"
        className="sm:col-span-2 xl:col-span-1"
      />
      <MetricCard
        label="Fixed-small accuracy"
        value={formatPercent(result.fixed_small_accuracy_pct)}
        hint={result.measured ? 'keyword-only measured' : 'projected (equals adaptive)'}
        icon={<Target className="size-4" />}
        tone="neutral"
        className="sm:col-span-2 xl:col-span-1"
      />
      <MetricCard
        label="Router accuracy"
        value={formatPercent(result.router_accuracy_pct)}
        hint="Estimator correctness vs expected tier"
        icon={<TrendingUp className="size-4" />}
        tone={result.router_accuracy_pct >= 70 ? 'easy' : 'moderate'}
        className="sm:col-span-2 xl:col-span-1"
      />
      <MetricCard
        label="Accuracy retention"
        value={formatPercent(result.accuracy_retention_pct)}
        hint={`${result.summary.passed_count}/${result.dataset_size} confidence passes`}
        icon={<CheckCircle2 className="size-4" />}
        tone={result.accuracy_retention_pct >= 90 ? 'easy' : 'moderate'}
      />
      <MetricCard
        label="Cache hit rate"
        value={formatPercent(result.cache_hit_rate)}
        hint={result.measured ? 'semantic cache; high-risk excluded' : 'not applicable in projected mode'}
        icon={<ShieldAlert className="size-4" />}
        tone={result.cache_hit_rate > 0 ? 'easy' : 'neutral'}
      />
      <MetricCard
        label="Fallback events"
        value={result.fallback_events.toLocaleString()}
        hint={result.measured ? 'provider/model failovers' : 'projected mode has no live calls'}
        icon={<ShieldAlert className="size-4" />}
        tone={result.fallback_events > 0 ? 'moderate' : 'neutral'}
        className="sm:col-span-2 xl:col-span-1"
      />
    </div>
  )
}
