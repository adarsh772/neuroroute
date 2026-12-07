import { Timer } from 'lucide-react'

import { Badge, Card, EmptyState, ProgressBar, SectionHeader } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { formatMs, formatTokens, formatUsd } from '@/lib/format'
import { NODE_META } from '@/lib/constants'

export function NodeTimingTimeline({
  timings,
  totalLatencyMs,
}: {
  timings: import('@/api/types').NodeTiming[]
  totalLatencyMs: number
}) {
  const maxDuration = Math.max(1, ...timings.map((timing) => timing.duration_ms))

  return (
    <Card className="p-4">
      <SectionHeader
        title="Node timing breakdown"
        description="Per-node wall-clock timing, token usage, and cost captured by the graph."
        actions={<Badge tone="neutral">{timings.length} records</Badge>}
      />
      {timings.length === 0 ? (
        <EmptyState
          className="mt-4 py-8"
          icon={<Timer className="size-4" />}
          title="No node timings"
          description="This trace does not contain structured timing records."
        />
      ) : (
        <div className="mt-4 space-y-3">
          {timings.map((timing, index) => {
            const meta = NODE_META[timing.node]
            return (
              <div
                key={`${timing.node}-${timing.started_at}-${index}`}
                className="rounded-lg border border-line/70 bg-background/30 p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2">
                    <span
                      className={cn(
                        'size-1.5 rounded-full',
                        timing.status === 'error'
                          ? 'bg-high-risk'
                          : timing.status === 'skipped'
                            ? 'bg-muted'
                            : 'bg-accent',
                      )}
                    />
                    <span className="text-xs font-medium text-foreground">
                      {meta?.label ?? timing.node}
                    </span>
                    <Badge
                      tone={
                        timing.status === 'error'
                          ? 'error'
                          : timing.status === 'skipped'
                            ? 'neutral'
                            : 'success'
                      }
                    >
                      {timing.status}
                    </Badge>
                    {timing.model ? (
                      <span className="hidden truncate font-mono text-[10px] text-muted sm:inline">
                        {timing.model}
                      </span>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-2 font-mono text-[10px] text-muted">
                    <span>{formatMs(timing.duration_ms)}</span>
                    <span>{formatTokens(timing.total_tokens)} tok</span>
                    <span>{formatUsd(timing.cost_usd)}</span>
                  </div>
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <ProgressBar
                    value={(timing.duration_ms / maxDuration) * 100}
                    tone={
                      timing.status === 'error'
                        ? 'highRisk'
                        : timing.status === 'skipped'
                          ? 'moderate'
                          : 'accent'
                    }
                    className="flex-1"
                  />
                  <span className="w-12 text-right font-mono text-[10px] text-muted">
                    {totalLatencyMs > 0
                      ? `${((timing.duration_ms / totalLatencyMs) * 100).toFixed(0)}%`
                      : '—'}
                  </span>
                </div>
                {timing.error ? (
                  <p className="mt-2 text-[11px] text-high-risk">{timing.error}</p>
                ) : null}
              </div>
            )
          })}
        </div>
      )}
    </Card>
  )
}
