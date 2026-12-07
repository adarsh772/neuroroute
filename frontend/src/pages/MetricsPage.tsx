import { ArrowUpRight, BarChart3, RefreshCw } from 'lucide-react'
import { useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { ParetoChart } from '@/components/charts/ParetoChart'
import {
  Badge,
  Button,
  Card,
  ErrorState,
  SectionHeader,
  Skeleton,
} from '@/components/ui/primitives'
import { CalibrationPanel } from '@/components/metrics/CalibrationPanel'
import { DateRangeFilter } from '@/components/metrics/DateRangeFilter'
import { HealthPanel } from '@/components/metrics/HealthPanel'
import { KpiGrid } from '@/components/metrics/KpiGrid'
import { SavingsOverview } from '@/components/metrics/SavingsOverview'
import { TierBreakdown } from '@/components/metrics/TierBreakdown'
import { PageHeader } from '@/components/layout/PageHeader'
import { useLatestBenchmarkResults } from '@/hooks/useBenchmark'
import { useMetrics } from '@/hooks/useMetrics'
import { formatDateTime } from '@/lib/format'

export function MetricsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const searchKey = searchParams.toString()
  const params = useMemo(() => {
    const next = new URLSearchParams(searchKey)
    return {
      start: next.get('start'),
      end: next.get('end'),
    }
  }, [searchKey])

  const metrics = useMetrics(params)
  const latestResults = useLatestBenchmarkResults()

  function applyRange(start: string | null, end: string | null) {
    const next = new URLSearchParams(searchParams)
    if (start) {
      next.set('start', start)
    } else {
      next.delete('start')
    }
    if (end) {
      next.set('end', end)
    } else {
      next.delete('end')
    }
    setSearchParams(next, { replace: true })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Overview"
        title="Routing KPIs"
        description="Cost, latency, confidence, escalation, and tier distribution across persisted traces."
        actions={
          <>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => void metrics.refetch()}
              loading={metrics.isFetching}
              leftIcon={<RefreshCw className="size-3.5" />}
            >
              Refresh
            </Button>
            <Link
              to="/benchmark"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line bg-surface-raised px-3 text-xs font-medium text-foreground transition-colors hover:border-accent/60 hover:text-accent"
            >
              Run benchmark
              <ArrowUpRight className="size-3.5" />
            </Link>
          </>
        }
      />

      <DateRangeFilter
        start={params.start}
        end={params.end}
        onApply={applyRange}
        onClear={() => setSearchParams(new URLSearchParams(), { replace: true })}
      />

      {metrics.isPending ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 8 }).map((_, index) => (
              <Skeleton key={index} className="h-32" />
            ))}
          </div>
          <Skeleton className="h-56" />
        </div>
      ) : metrics.isError ? (
        <ErrorState
          title="Could not load metrics"
          error={metrics.error}
          onRetry={() => void metrics.refetch()}
        />
      ) : metrics.data ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="neutral">
              <BarChart3 className="size-3" />
              {metrics.data.total_requests.toLocaleString()} requests
            </Badge>
            <span className="font-mono text-[10px] text-muted">
              window {formatDateTime(metrics.data.window_start)} →{' '}
              {formatDateTime(metrics.data.window_end)}
            </span>
            <span className="font-mono text-[10px] text-muted">
              generated {formatDateTime(metrics.data.generated_at)}
            </span>
          </div>
          <KpiGrid metrics={metrics.data} />
          <div className="grid gap-4 xl:grid-cols-2">
            <SavingsOverview metrics={metrics.data} />
            <TierBreakdown metrics={metrics.data} />
          </div>
          <Card className="p-4">
            <SectionHeader
              title="Cost vs accuracy Pareto"
              description="Adaptive, fixed-large, fixed-small, and ablation arms from the latest measured benchmark JSON."
              actions={
                <Badge tone={latestResults.data?.available ? 'success' : 'neutral'}>
                  {latestResults.data?.available ? 'measured JSON' : 'no results yet'}
                </Badge>
              }
            />
            <div className="mt-3">
              <ParetoChart
                ablations={
                  latestResults.data?.benchmark?.ablations ?? {}
                }
              />
            </div>
            {latestResults.data?.available ? (
              <p className="mt-2 font-mono text-[10px] text-muted">
                {latestResults.data.path}
              </p>
            ) : (
              <p className="mt-2 text-xs text-muted">
                Run <code className="font-mono">python scripts/run_full_eval.py --quick</code>{' '}
                to populate this chart from a real run.
              </p>
            )}
          </Card>
          <CalibrationPanel params={params} />
          <HealthPanel />
        </div>
      ) : null}
    </div>
  )
}
