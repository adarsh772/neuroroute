import { CheckCircle2, DollarSign, GitCompare, Timer } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import type { CompareResponse } from '@/api/types'
import {
  Badge,
  Card,
  ProgressBar,
  SectionHeader,
} from '@/components/ui/primitives'
import { formatMs, formatPercent, formatUsd } from '@/lib/format'

export function ComparisonCard({ data }: { data: CompareResponse }) {
  const { adaptive, fixed, savings } = data
  const costMax = Math.max(fixed.cost_usd, adaptive.estimated_cost_usd, 0.000001)
  const latencyMax = Math.max(fixed.latency_ms, adaptive.total_latency_ms, 1)
  const savingsUnavailable =
    !adaptive.cache_hit &&
    (adaptive.stop_reason === 'error_degraded' ||
      adaptive.degraded ||
      (adaptive.total_tokens === 0 && adaptive.degradation_reasons.length > 0))
  const adaptiveCheaper = adaptive.estimated_cost_usd < fixed.cost_usd
  const adaptiveFaster = adaptive.total_latency_ms < fixed.latency_ms

  return (
    <Card className="p-4">
      <SectionHeader
        title="Adaptive vs fixed-large"
        description="The same prompt through the router and a static large-model baseline."
        actions={
          <div className="flex flex-wrap gap-1.5">
            <Badge tone={fixed.mode === 'measured' ? 'warning' : 'accent'}>
              {fixed.mode}
            </Badge>
            <Badge tone={adaptiveCheaper ? 'success' : 'neutral'}>
              cost {adaptiveCheaper ? 'adaptive' : 'fixed'}
            </Badge>
            <Badge tone={adaptiveFaster ? 'success' : 'neutral'}>
              latency {adaptiveFaster ? 'adaptive' : 'fixed'}
            </Badge>
            <Link to="/benchmark" className="inline-flex">
              <Badge tone="accent">accuracy: benchmark</Badge>
            </Link>
            {adaptive.degraded ? <Badge tone="error">degraded</Badge> : null}
            {fixed.cached ? <Badge tone="success">cached</Badge> : null}
          </div>
        }
      />

      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <ComparisonColumn
          title="Adaptive route"
          subtitle={`${adaptive.response_tier ?? '—'} tier · ${adaptive.node_timings.length} records`}
          tone="accent"
          cost={adaptive.estimated_cost_usd}
          latency={adaptive.total_latency_ms}
          costMax={costMax}
          latencyMax={latencyMax}
          icon={<GitCompare className="size-4" />}
        />
        <ComparisonColumn
          title="Fixed large"
          subtitle={fixed.model}
          tone="neutral"
          cost={fixed.cost_usd}
          latency={fixed.latency_ms}
          costMax={costMax}
          latencyMax={latencyMax}
          icon={<CheckCircle2 className="size-4" />}
        />
      </div>

      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        <div
          className={
            savingsUnavailable
              ? 'rounded-lg border border-line bg-background/40 p-3'
              : 'rounded-lg border border-easy/20 bg-easy/5 p-3'
          }
        >
          <p
            className={`flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.08em] ${
              savingsUnavailable ? 'text-muted' : 'text-easy'
            }`}
          >
            <DollarSign className="size-3" />
            Cost saved
          </p>
          <p className="mt-1 font-mono text-lg font-semibold text-foreground">
            {savingsUnavailable ? (
              <span className="text-xs text-muted">Savings: N/A (degraded run)</span>
            ) : (
              <>
                {formatUsd(savings.cost_savings_usd)}{' '}
                <span className="text-xs text-easy">{formatPercent(savings.cost_savings_pct)}</span>
              </>
            )}
          </p>
        </div>
        <div className="rounded-lg border border-easy/20 bg-easy/5 p-3">
          <p className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.08em] text-easy">
            <Timer className="size-3" />
            Latency saved
          </p>
          <p className="mt-1 font-mono text-lg font-semibold text-foreground">
            {formatMs(savings.latency_savings_ms)}{' '}
            <span className="text-xs text-easy">{formatPercent(savings.latency_savings_pct)}</span>
          </p>
        </div>
      </div>

      {fixed.final_response ? (
        <details className="mt-3 rounded-lg border border-line bg-background/40 p-3">
          <summary className="cursor-pointer text-xs text-muted hover:text-foreground">
            Fixed-large response
          </summary>
          <p className="mt-2 whitespace-pre-wrap text-xs leading-6 text-muted-strong">
            {fixed.final_response}
          </p>
        </details>
      ) : null}
    </Card>
  )
}

function ComparisonColumn({
  title,
  subtitle,
  tone,
  cost,
  latency,
  costMax,
  latencyMax,
  icon,
}: {
  title: string
  subtitle: string
  tone: 'accent' | 'neutral'
  cost: number
  latency: number
  costMax: number
  latencyMax: number
  icon: ReactNode
}) {
  const toneClass = tone === 'accent' ? 'text-accent border-accent/20 bg-accent/5' : 'text-muted-strong border-line bg-background/30'
  return (
    <div className={`rounded-lg border p-3 ${toneClass}`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          {icon}
          <div className="min-w-0">
            <p className="text-xs font-medium text-foreground">{title}</p>
            <p className="truncate font-mono text-[10px] text-muted">{subtitle}</p>
          </div>
        </div>
      </div>
      <div className="mt-3 space-y-2">
        <div>
          <div className="flex items-center justify-between text-[10px] text-muted">
            <span>Cost</span>
            <span className="font-mono text-muted-strong">{formatUsd(cost)}</span>
          </div>
          <ProgressBar value={(cost / costMax) * 100} tone={tone === 'accent' ? 'accent' : 'moderate'} className="mt-1" />
        </div>
        <div>
          <div className="flex items-center justify-between text-[10px] text-muted">
            <span>Latency</span>
            <span className="font-mono text-muted-strong">{formatMs(latency)}</span>
          </div>
          <ProgressBar value={(latency / latencyMax) * 100} tone={tone === 'accent' ? 'accent' : 'moderate'} className="mt-1" />
        </div>
      </div>
    </div>
  )
}
