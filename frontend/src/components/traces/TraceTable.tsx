import { ChevronRight, SearchX } from 'lucide-react'

import type { TraceListResponse, TraceSummary } from '@/api/types'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Skeleton,
  StatusDot,
} from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import {
  formatDateTime,
  formatMs,
  formatPercent,
  formatScore,
  formatTokens,
  formatUsd,
  truncate,
} from '@/lib/format'
import { getTierMeta } from '@/lib/pathway'

export function TraceTable({
  data,
  loading,
  error,
  onSelect,
  onRetry,
}: {
  data: TraceListResponse | undefined
  loading: boolean
  error: unknown
  onSelect: (traceId: string) => void
  onRetry: () => void
}) {
  if (error) {
    return <ErrorState title="Could not load traces" error={error} onRetry={onRetry} />
  }

  if (loading && !data) {
    return (
      <Card className="p-4">
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-12" />
          ))}
        </div>
      </Card>
    )
  }

  if (!data || data.items.length === 0) {
    return (
      <EmptyState
        icon={<SearchX className="size-4" />}
        title="No traces found"
        description="Run an inference request or adjust the filters to inspect persisted executions."
      />
    )
  }

  return (
    <Card className="overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[1180px] border-collapse text-left">
          <thead>
            <tr className="border-b border-line bg-background/40 text-[10px] uppercase tracking-[0.08em] text-muted">
              <th className="min-w-[150px] px-3 py-2.5 font-medium">Time</th>
              <th className="min-w-[240px] px-3 py-2.5 font-medium">Prompt</th>
              <th className="min-w-[110px] px-3 py-2.5 font-medium">Tier</th>
              <th className="min-w-[110px] px-3 py-2.5 font-medium">Confidence</th>
              <th className="min-w-[100px] px-3 py-2.5 font-medium">Latency</th>
              <th className="min-w-[110px] px-3 py-2.5 font-medium">Cost</th>
              <th className="min-w-[120px] px-3 py-2.5 font-medium">Saved</th>
              <th className="min-w-[220px] px-3 py-2.5 font-medium">Flags</th>
              <th className="min-w-[90px] px-3 py-2.5 font-medium" />
            </tr>
          </thead>
          <tbody className={cn(loading && 'opacity-60')}>
            {data.items.map((trace) => (
              <TraceRow key={trace.trace_id} trace={trace} onSelect={onSelect} />
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function TraceRow({
  trace,
  onSelect,
}: {
  trace: TraceSummary
  onSelect: (traceId: string) => void
}) {
  const tier = getTierMeta(trace.complexity_tier)
  const savings = trace.baseline_cost_usd - trace.estimated_cost_usd
  const savingsPct =
    trace.baseline_cost_usd > 0
      ? (savings / trace.baseline_cost_usd) * 100
      : 0

  return (
    <tr
      className="cursor-pointer border-b border-line/60 text-xs transition-colors last:border-0 hover:bg-line/20"
      onClick={() => onSelect(trace.trace_id)}
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault()
          onSelect(trace.trace_id)
        }
      }}
      tabIndex={0}
      role="button"
      aria-label={`Open trace ${trace.trace_id}`}
    >
      <td className="whitespace-nowrap px-3 py-3 font-mono text-[10px] text-muted">
        {formatDateTime(trace.created_at)}
      </td>
      <td className="max-w-72 px-3 py-3">
        <p className="truncate text-foreground">{truncate(trace.prompt, 96)}</p>
        <p className="mt-0.5 font-mono text-[10px] text-muted">
          {trace.response_tier ?? '—'} · {formatTokens(trace.total_tokens)} tok
        </p>
      </td>
      <td className="px-3 py-3">
        <Badge tone={trace.complexity_tier === 'easy' ? 'easy' : trace.complexity_tier === 'moderate' ? 'moderate' : 'highRisk'}>
          <span className={cn('size-1.5 rounded-full', tier.dotClass)} />
          {tier.label}
        </Badge>
      </td>
      <td className="px-3 py-3">
        <span className="flex items-center gap-1.5 font-mono text-[11px] text-muted-strong">
          <StatusDot tone={trace.confidence_passed ? 'ok' : 'error'} />
          {formatScore(trace.confidence_score)}
        </span>
      </td>
      <td className="px-3 py-3 font-mono text-[11px] text-muted-strong">
        {formatMs(trace.total_latency_ms)}
      </td>
      <td className="px-3 py-3 font-mono text-[11px] text-muted-strong">
        {formatUsd(trace.estimated_cost_usd)}
      </td>
      <td className="whitespace-nowrap px-3 py-3">
        <p className="font-mono text-[11px] text-easy">{formatUsd(savings)}</p>
        <p className="font-mono text-[10px] text-muted">{formatPercent(savingsPct)}</p>
      </td>
      <td className="min-w-[220px] px-3 py-3">
        <div className="flex flex-wrap gap-1">
          {trace.escalated ? <Badge tone="warning">esc ×{trace.escalation_count}</Badge> : null}
          {trace.degraded ? <Badge tone="error">degraded</Badge> : null}
          {trace.used_rag ? <Badge tone="accent">rag</Badge> : null}
          {trace.used_tools ? <Badge tone="accent">tool</Badge> : null}
          {trace.used_verifier ? <Badge tone="neutral">verifier</Badge> : null}
        </div>
      </td>
      <td className="px-3 py-3 text-right">
        <Button
          size="sm"
          variant="ghost"
          rightIcon={<ChevronRight className="size-3.5" />}
          onClick={(event) => {
            event.stopPropagation()
            onSelect(trace.trace_id)
          }}
        >
          View
        </Button>
      </td>
    </tr>
  )
}
