import { BrainCircuit, History, RefreshCw, Sparkles, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'

import type { OptimizerCurveRound, PolicyBucket } from '@/api/types'
import { OptimizerCurveChart } from '@/components/charts/OptimizerCurveChart'
import { PageHeader } from '@/components/layout/PageHeader'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Input,
  MetricCard,
  SectionHeader,
  Skeleton,
  Switch,
} from '@/components/ui/primitives'
import { useToast } from '@/components/ui/Toast'
import {
  useOptimizerCurve,
  usePolicy,
  useRetrainPolicy,
  useRollbackPolicy,
} from '@/hooks/useOptimizer'
import { TIER_META, TIER_ORDER } from '@/lib/constants'
import { formatDateTime, formatPercent, formatScore } from '@/lib/format'

export function OptimizerPage() {
  const toast = useToast()
  const policy = usePolicy()
  const curve = useOptimizerCurve()
  const retrain = useRetrainPolicy()
  const rollback = useRollbackPolicy()
  const [minSamples, setMinSamples] = useState('')
  const [activate, setActivate] = useState(false)
  const [rollbackVersion, setRollbackVersion] = useState('')

  const snapshot = policy.data
  const buckets = snapshot?.policy.buckets ?? {}
  const metrics = {
    ...(snapshot?.metrics ?? {}),
    ...(snapshot?.policy.metrics ?? {}),
  }
  const hasActivePolicy = Boolean(snapshot?.active)

  useEffect(() => {
    setActivate(hasActivePolicy)
  }, [hasActivePolicy])

  function submit() {
    const parsed = minSamples.trim() ? Number(minSamples) : null
    if (parsed !== null && (!Number.isFinite(parsed) || parsed < 1)) {
      toast.error('Invalid minimum samples', 'Enter a positive integer or leave it blank.')
      return
    }
    // Bootstrap the first learned policy.  Once a policy is active the switch
    // is bound to the backend's active state and can be toggled for retrains.
    const shouldActivate = hasActivePolicy ? activate : true
    retrain.mutate(
      { min_samples: parsed, activate: shouldActivate },
      {
        onSuccess: (result) => {
          if (result.trained) {
            toast.success(
              `Policy v${result.version} learned`,
              `${result.samples_used} traces · ${result.message}`,
            )
          } else {
            toast.info('No policy learned', result.message)
          }
        },
        onError: (error) => {
          toast.error('Retrain failed', error instanceof Error ? error.message : 'Unknown error')
        },
      },
    )
  }

  function submitRollback() {
    const parsed = Number(rollbackVersion)
    if (!Number.isInteger(parsed) || parsed < 1) {
      toast.error('Invalid version', 'Enter the positive integer version to restore.')
      return
    }
    rollback.mutate(
      { version: parsed },
      {
        onSuccess: (result) => {
          toast.success(`Policy v${result.version} restored`, 'The planner now uses this version.')
        },
        onError: (error) => {
          toast.error(
            'Rollback failed',
            error instanceof Error ? error.message : 'Unknown error',
          )
        },
      },
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Optimization"
        title="Self-optimizing router"
        description="Learn a routing policy from persisted traces. The planner consults the active policy per complexity bucket; high-risk requests always keep retrieval and verification."
        actions={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void policy.refetch()}
            loading={policy.isFetching}
            leftIcon={<RefreshCw className="size-3.5" />}
          >
            Refresh
          </Button>
        }
      />

      {policy.isPending ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
      ) : policy.isError ? (
        <ErrorState
          title="Could not load optimizer policy"
          error={policy.error}
          onRetry={() => void policy.refetch()}
        />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              label="Policy version"
              value={snapshot?.version ? `v${snapshot.version}` : '—'}
              hint={snapshot?.active ? 'Active in the planner' : 'Not active'}
              icon={<BrainCircuit className="size-4" />}
              tone={snapshot?.active ? 'accent' : 'neutral'}
            />
            <MetricCard
              label="Training samples"
              value={String(metrics.total_samples ?? 0)}
              hint={`minimum ${String(metrics.min_samples ?? '—')} traces`}
              icon={<Sparkles className="size-4" />}
              tone="easy"
            />
            <MetricCard
              label="Target pass rate"
              value={
                metrics.target_pass_rate === undefined
                  ? '—'
                  : formatPercent(Number(metrics.target_pass_rate) * 100)
              }
              hint="Buckets are tuned to clear this gate"
              icon={<TriangleAlert className="size-4" />}
              tone="moderate"
            />
            <MetricCard
              label="Created"
              value={snapshot?.created_at ? formatDateTime(snapshot.created_at) : '—'}
              hint={snapshot?.active ? 'Persisted policy_state row' : 'No active policy'}
              icon={<RefreshCw className="size-4" />}
              tone="neutral"
            />
          </div>

          <Card className="p-4">
            <SectionHeader
              title="Learn a new policy"
              description="Aggregates recent persisted traces by complexity bucket. Requires at least OPTIMIZER_MIN_SAMPLES traces unless overridden."
            />
            <div className="mt-4 grid gap-3 lg:grid-cols-[0.6fr_1fr_auto] lg:items-end">
              <Input
                label="Minimum samples"
                type="number"
                min={1}
                placeholder={`Default: ${String(metrics.min_samples ?? '—')}`}
                value={minSamples}
                onChange={(event) => setMinSamples(event.target.value)}
              />
              <Switch
                checked={activate}
                onChange={setActivate}
                disabled={!hasActivePolicy}
                label="Activate learned policy"
                description={
                  hasActivePolicy
                    ? "When enabled, the new snapshot becomes the planner's routing policy immediately."
                    : 'No active policy yet. The first learned policy will be activated automatically.'
                }
              />
              <Button
                variant="primary"
                onClick={submit}
                loading={retrain.isPending}
                leftIcon={<BrainCircuit className="size-4" />}
              >
                Retrain policy
              </Button>
            </div>
            {retrain.data && !retrain.data.trained ? (
              <p className="mt-3 rounded-lg border border-moderate/30 bg-moderate/5 px-3 py-2 text-xs text-moderate">
                {retrain.data.message}
              </p>
            ) : null}
          </Card>

          <Card className="p-4">
            <SectionHeader
              title="Rollback policy"
              description="Restore a previous versioned policy snapshot. Rollback is atomic and keeps the audit trail."
            />
            <div className="mt-4 grid gap-3 sm:grid-cols-[0.5fr_auto] sm:items-end">
              <Input
                label="Policy version"
                type="number"
                min={1}
                placeholder="e.g. 2"
                value={rollbackVersion}
                onChange={(event) => setRollbackVersion(event.target.value)}
              />
              <Button
                variant="secondary"
                onClick={submitRollback}
                loading={rollback.isPending}
                leftIcon={<History className="size-4" />}
              >
                Restore version
              </Button>
            </div>
          </Card>

          <Card className="p-4">
            <SectionHeader
              title="Optimization curve"
              description="Measured cost per request and accuracy across optimizer rounds. Run the script below to refresh the evidence."
              actions={
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => void curve.refetch()}
                  loading={curve.isFetching}
                  leftIcon={<RefreshCw className="size-3.5" />}
                >
                  Refresh
                </Button>
              }
            />
            {curve.data?.available ? (
              <>
                <div className="mt-3">
                  <OptimizerCurveChart rounds={curve.data.rounds} />
                </div>
                <BeforeAfterTable
                  before={curve.data.before}
                  after={curve.data.after}
                />
                <p className="mt-2 font-mono text-[10px] text-muted">
                  source {curve.data.path} · generated {curve.data.generated_at}
                </p>
              </>
            ) : (
              <div className="mt-3 rounded-lg border border-dashed border-line p-4 text-xs text-muted">
                <p className="font-medium text-foreground">No curve saved yet</p>
                <p className="mt-1">Run:</p>
                <pre className="mt-2 overflow-x-auto rounded bg-background/60 p-2 font-mono text-[11px]">
                  {curve.data?.command ?? 'python scripts/run_optimizer_curve.py --rounds 4'}
                </pre>
              </div>
            )}
          </Card>

          <Card className="overflow-hidden">
            <div className="p-4 pb-0">
              <SectionHeader
                title="Learned routing buckets"
                description="Each bucket maps a complexity tier to a target model tier, augmentation flags, and a confidence floor."
                actions={
                  <Badge tone={snapshot?.active ? 'success' : 'neutral'}>
                    {snapshot?.active ? 'active' : 'inactive'}
                  </Badge>
                }
              />
            </div>
            {Object.keys(buckets).length === 0 ? (
              <div className="p-4">
                <EmptyState
                  title="No policy learned yet"
                  description="Run inference or the benchmark to persist traces, then retrain. The planner keeps using estimator heuristics until a policy is active."
                  icon={<BrainCircuit className="size-4" />}
                />
              </div>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[820px] border-collapse text-left">
                  <thead>
                    <tr className="border-y border-line bg-background/40 text-[10px] uppercase tracking-[0.08em] text-muted">
                      <th className="px-3 py-2.5 font-medium">Bucket</th>
                      <th className="px-3 py-2.5 font-medium">Target tier</th>
                      <th className="px-3 py-2.5 font-medium">RAG</th>
                      <th className="px-3 py-2.5 font-medium">Tool</th>
                      <th className="px-3 py-2.5 font-medium">Verifier</th>
                      <th className="px-3 py-2.5 font-medium">Min confidence</th>
                      <th className="px-3 py-2.5 font-medium">Samples</th>
                      <th className="px-3 py-2.5 font-medium">Pass rate</th>
                      <th className="px-3 py-2.5 font-medium">Bandit arms (mean · n)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sortBuckets(buckets).map(([name, bucket]) => (
                      <PolicyRow key={name} name={name} bucket={bucket} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card className="p-4">
            <SectionHeader
              title="Active policy payload"
              description="The exact snapshot the API persists and the planner consumes."
            />
            <pre className="mt-3 max-h-80 overflow-auto rounded-lg border border-line bg-background/60 p-3 font-mono text-[11px] leading-5 text-muted-strong">
              {JSON.stringify(snapshot?.policy ?? {}, null, 2)}
            </pre>
          </Card>
        </>
      )}
    </div>
  )
}

function sortBuckets(buckets: Record<string, PolicyBucket>) {
  return Object.entries(buckets).sort(
    (a, b) => bucketRank(a[0]) - bucketRank(b[0]),
  )
}

function bucketRank(name: string) {
  const index = TIER_ORDER.indexOf(name as (typeof TIER_ORDER)[number])
  return index === -1 ? TIER_ORDER.length : index
}

function BeforeAfterTable({
  before,
  after,
}: {
  before: Partial<OptimizerCurveRound>
  after: Partial<OptimizerCurveRound>
}) {
  const rows: Array<[string, string, string]> = [
    ['Round', String(before.round ?? '—'), String(after.round ?? '—')],
    [
      'Cost / request',
      before.avg_cost_usd === undefined ? '—' : `$${before.avg_cost_usd.toFixed(6)}`,
      after.avg_cost_usd === undefined ? '—' : `$${after.avg_cost_usd.toFixed(6)}`,
    ],
    [
      'Accuracy',
      before.accuracy_pct === undefined ? '—' : `${before.accuracy_pct.toFixed(2)}%`,
      after.accuracy_pct === undefined ? '—' : `${after.accuracy_pct.toFixed(2)}%`,
    ],
    [
      'Cheapest sufficient start',
      before.cheapest_sufficient_rate === undefined
        ? '—'
        : `${(before.cheapest_sufficient_rate * 100).toFixed(1)}%`,
      after.cheapest_sufficient_rate === undefined
        ? '—'
        : `${(after.cheapest_sufficient_rate * 100).toFixed(1)}%`,
    ],
    [
      'Escalation rate',
      before.escalation_rate === undefined
        ? '—'
        : `${(before.escalation_rate * 100).toFixed(1)}%`,
      after.escalation_rate === undefined
        ? '—'
        : `${(after.escalation_rate * 100).toFixed(1)}%`,
    ],
  ]
  return (
    <div className="mt-3 overflow-x-auto rounded-lg border border-line">
      <table className="w-full text-left text-xs">
        <thead className="border-b border-line bg-background/40 text-[10px] uppercase tracking-[0.08em] text-muted">
          <tr>
            <th className="px-3 py-2 font-medium">Metric</th>
            <th className="px-3 py-2 font-medium">Before (round 1)</th>
            <th className="px-3 py-2 font-medium">After (latest)</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, first, last]) => (
            <tr key={label} className="border-b border-line/60 last:border-0">
              <td className="px-3 py-2 text-muted">{label}</td>
              <td className="px-3 py-2 font-mono text-muted-strong">{first}</td>
              <td className="px-3 py-2 font-mono text-foreground">{last}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function PolicyRow({ name, bucket }: { name: string; bucket: PolicyBucket }) {
  const meta = TIER_META[name as keyof typeof TIER_META]
  return (
    <tr className="border-b border-line/60 text-xs text-muted-strong last:border-0">
      <td className="px-3 py-2.5">
        <span className="flex items-center gap-2 text-foreground">
          <span className={`size-2 rounded-full ${meta?.dotClass ?? 'bg-muted'}`} />
          {meta?.label ?? name}
        </span>
      </td>
      <td className="px-3 py-2.5">
        <Badge tone="neutral">{bucket.target_tier}</Badge>
      </td>
      <td className="px-3 py-2.5">{bucket.needs_rag ? 'yes' : '—'}</td>
      <td className="px-3 py-2.5">{bucket.needs_tool ? 'yes' : '—'}</td>
      <td className="px-3 py-2.5">{bucket.needs_verifier ? 'yes' : '—'}</td>
      <td className="px-3 py-2.5 font-mono">{formatScore(bucket.min_confidence)}</td>
      <td className="px-3 py-2.5 font-mono">{bucket.samples}</td>
      <td className="px-3 py-2.5 font-mono">{formatPercent(bucket.pass_rate * 100)}</td>
      <td className="px-3 py-2.5 font-mono text-[10px]">
        {bucket.arms
          ? Object.entries(bucket.arms)
              .map(([tier, arm]) => `${tier} ${arm.mean.toFixed(2)}·${arm.n}`)
              .join('  ')
          : '—'}
      </td>
    </tr>
  )
}
