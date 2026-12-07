import { FlaskConical, Play, TriangleAlert } from 'lucide-react'
import { useState } from 'react'

import type { BaselineMode, BenchmarkRunResponse } from '@/api/types'
import { BenchmarkPromptSelector } from '@/components/benchmark/BenchmarkPromptSelector'
import { BenchmarkResultsTable } from '@/components/benchmark/BenchmarkResultsTable'
import { BenchmarkSummaryCards } from '@/components/benchmark/BenchmarkSummaryCards'
import { BenchmarkComparisonChart } from '@/components/charts/BenchmarkComparisonChart'
import { BaselineModeSelect } from '@/components/inference/BaselineModeSelect'
import { PageHeader } from '@/components/layout/PageHeader'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Input,
  SectionHeader,
  Spinner,
  Switch,
} from '@/components/ui/primitives'
import { useToast } from '@/components/ui/Toast'
import { useBenchmark } from '@/hooks/useBenchmark'
import { useElapsed } from '@/hooks/useElapsed'
import { useSessionState } from '@/hooks/useSessionState'
import { BENCHMARK_PROMPTS, BENCHMARK_SUITE_SIZE } from '@/lib/benchmarkPrompts'
import { formatDateTime, formatDurationSeconds } from '@/lib/format'

const ALL_PROMPT_IDS = BENCHMARK_PROMPTS.map((prompt) => prompt.id)

export function BenchmarkPage() {
  const toast = useToast()
  const benchmark = useBenchmark()
  const elapsed = useElapsed(benchmark.isPending)
  const [runName, setRunName] = useState(
    `dashboard-${new Date().toISOString().slice(0, 10)}`,
  )
  const [selectedIds, setSelectedIds] = useState<string[]>(ALL_PROMPT_IDS)
  const [baselineMode, setBaselineMode] = useState<BaselineMode>('measured')
  const [persistTraces, setPersistTraces] = useState(true)
  const [lastResult, setLastResult] = useSessionState<BenchmarkRunResponse | null>(
    'neuroroute:last-benchmark',
    null,
  )
  const [lastPersisted, setLastPersisted] = useSessionState<boolean>(
    'neuroroute:last-benchmark-persisted',
    true,
  )

  function runBenchmark() {
    if (selectedIds.length === 0) {
      toast.error('Select at least one prompt', 'The benchmark subset cannot be empty.')
      return
    }
    benchmark.mutate(
      {
        payload: {
          run_name: runName.trim() || 'dashboard-run',
          baseline_mode: baselineMode,
          prompt_ids: selectedIds,
          persist_traces: persistTraces,
        },
      },
      {
        onSuccess: (data) => {
          setLastResult(data)
          setLastPersisted(persistTraces)
          toast.success(
            'Benchmark complete',
            `${data.results.length} prompts · ${data.cost_savings_pct.toFixed(1)}% cost saved.`,
          )
        },
      },
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Evaluation"
        title="Benchmark suite"
        description={`Run the ${BENCHMARK_SUITE_SIZE}-prompt suite or a selected subset. The backend executes prompts sequentially and returns a synchronous result.`}
        actions={
          <Badge tone="neutral">
            <FlaskConical className="size-3" />
            {selectedIds.length} / {BENCHMARK_PROMPTS.length} prompts
          </Badge>
        }
      />

      <div className="grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
        <BenchmarkPromptSelector
          selectedIds={selectedIds}
          onChange={setSelectedIds}
          disabled={benchmark.isPending}
        />

        <div className="space-y-4">
          <Card className="p-4">
            <SectionHeader
              title="Run configuration"
              description="A synchronous benchmark can take several minutes with the full suite."
            />
            <div className="mt-3 space-y-3">
              <Input
                label="Run name"
                value={runName}
                onChange={(event) => setRunName(event.target.value)}
                disabled={benchmark.isPending}
              />
              <BaselineModeSelect
                value={baselineMode}
                onChange={setBaselineMode}
                disabled={benchmark.isPending}
              />
              <Switch
                checked={persistTraces}
                onChange={setPersistTraces}
                disabled={benchmark.isPending}
                label="Persist traces"
                description="When enabled, each prompt result links to its trace detail page."
              />
            </div>
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                {benchmark.isPending ? (
                  <Badge tone="accent">
                    <Spinner className="size-3" />
                    {formatDurationSeconds(elapsed)}
                  </Badge>
                ) : (
                  <Badge tone="neutral">{selectedIds.length} prompts selected</Badge>
                )}
              </div>
              <Button
                variant="primary"
                onClick={runBenchmark}
                loading={benchmark.isPending}
                disabled={selectedIds.length === 0}
                leftIcon={<Play className="size-4" />}
              >
                Run benchmark
              </Button>
            </div>
          </Card>

          <Card className="border-moderate/25 bg-moderate/5 p-4">
            <div className="flex items-start gap-2.5">
              <TriangleAlert className="mt-0.5 size-4 shrink-0 text-moderate" />
              <div>
                <p className="text-xs font-medium text-foreground">
                  Measured baselines are opt-in
                </p>
                <p className="mt-1 text-[11px] leading-5 text-muted">
                  Projected mode uses configured large-tier pricing and typical latency.
                  Measured mode makes one real fixed-large call per prompt and can be slow.
                </p>
              </div>
            </div>
          </Card>
        </div>
      </div>

      {benchmark.isError ? (
        <ErrorState
          title="Benchmark failed"
          error={benchmark.error}
          onRetry={runBenchmark}
        />
      ) : null}

      {benchmark.isPending && !lastResult ? (
        <Card className="flex min-h-56 flex-col items-center justify-center gap-3 p-8 text-center">
          <Spinner className="size-5" />
          <p className="text-sm font-medium text-foreground">Running the benchmark suite</p>
          <p className="max-w-lg text-xs leading-5 text-muted">
            Prompts execute sequentially. Keep this tab open; the request uses an extended
            timeout and has no server-side progress endpoint.
          </p>
        </Card>
      ) : lastResult ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="success">Latest result</Badge>
            <span className="text-xs text-muted">
              {lastResult.run_name} · {formatDateTime(lastResult.created_at)}
            </span>
            <span className="font-mono text-[10px] text-muted">{lastResult.run_id}</span>
          </div>
          <BenchmarkSummaryCards result={lastResult} />
          <BenchmarkComparisonChart
            fixedCost={lastResult.fixed_total_cost_usd}
            adaptiveCost={lastResult.adaptive_total_cost_usd}
            fixedLatency={lastResult.fixed_avg_latency_ms}
            adaptiveLatency={lastResult.adaptive_avg_latency_ms}
          />
          <BenchmarkResultsTable result={lastResult} tracesPersisted={lastPersisted} />
        </div>
      ) : (
        <EmptyState
          icon={<FlaskConical className="size-4" />}
          title="No benchmark result yet"
          description="Choose a subset and run the suite to see aggregate savings, retention, and per-prompt results."
        />
      )}
    </div>
  )
}
