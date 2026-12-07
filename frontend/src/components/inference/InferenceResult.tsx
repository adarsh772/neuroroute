import {
  Activity,
  ArrowUpRight,
  Coins,
  Gauge,
  Timer,
  TriangleAlert,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import type { CompareResponse, InferenceResponse } from '@/api/types'
import {
  Badge,
  Card,
  MetricCard,
  SectionHeader,
} from '@/components/ui/primitives'
import { ComparisonCard } from '@/components/inference/ComparisonCard'
import { ResponseViewer } from '@/components/inference/ResponseViewer'
import { ConfidencePanel } from '@/components/pathway/ConfidencePanel'
import { EscalationTimeline } from '@/components/pathway/EscalationTimeline'
import { NodeTimingTimeline } from '@/components/pathway/NodeTimingTimeline'
import { PathwayGraph } from '@/components/pathway/PathwayGraph'
import { VerificationPanel } from '@/components/pathway/VerificationPanel'
import {
  formatMs,
  formatPercent,
  formatScore,
  formatTokens,
  formatUsd,
  truncateWords,
} from '@/lib/format'
import { getTierMeta, getVerifierScore } from '@/lib/pathway'

export function InferenceResult({
  result,
  comparison,
}: {
  result: InferenceResponse
  comparison?: CompareResponse
}) {
  const tier = getTierMeta(result.complexity_tier)
  const verifierScore = getVerifierScore(result)
  const savingsUnavailable =
    !result.cache_hit &&
    (result.stop_reason === 'error_degraded' ||
      result.degraded ||
      (result.total_tokens === 0 && result.degradation_reasons.length > 0))

  return (
    <div className="space-y-4">
      {comparison ? <ComparisonCard data={comparison} /> : null}

      <Card className="p-4">
        <SectionHeader
          title="Adaptive result"
          description={
            <span className="flex flex-wrap items-center gap-1.5">
              <Badge tone="accent">{tier.label}</Badge>
              <Badge tone="neutral">complexity {formatScore(result.complexity_score)}</Badge>
              <Badge tone={result.confidence_passed ? 'success' : 'error'}>
                confidence {formatScore(result.confidence_score)}
              </Badge>
              {result.escalated ? <Badge tone="warning">escalated ×{result.escalation_count}</Badge> : null}
              {result.degraded ? <Badge tone="error">degraded</Badge> : null}
              {result.router_source ? (
                <Badge tone="neutral">router {result.router_source}</Badge>
              ) : null}
              {result.response_provider ? (
                <Badge tone="neutral">{result.response_provider}</Badge>
              ) : null}
              {result.response_model ? (
                <Badge tone="neutral">{result.response_model}</Badge>
              ) : null}
              {result.observed_tier ? (
                <Badge tone="neutral">observed {result.observed_tier}</Badge>
              ) : null}
              {result.stop_reason && result.stop_reason !== 'confidence_met' ? (
                <Badge tone="warning">{result.stop_reason.replace(/_/g, ' ')}</Badge>
              ) : null}
              {result.cache_hit ? <Badge tone="success">cached</Badge> : null}
              {result.used_vision ? <Badge tone="accent">vision</Badge> : null}
              {result.used_audio ? <Badge tone="accent">audio</Badge> : null}
            </span>
          }
          actions={
            <Link
              to={`/traces/${result.trace_id}`}
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line bg-surface-raised px-3 text-xs font-medium text-foreground transition-colors hover:border-accent/60 hover:text-accent"
            >
              Open trace
              <ArrowUpRight className="size-3.5" />
            </Link>
          }
        />

        {result.degraded && result.degradation_reasons.length > 0 ? (
          <div className="mt-3 flex items-start gap-2 rounded-lg border border-high-risk/30 bg-high-risk/5 p-2.5 text-xs leading-5 text-high-risk">
            <TriangleAlert className="mt-0.5 size-3.5 shrink-0" />
            <span>{result.degradation_reasons.join(', ')}</span>
          </div>
        ) : null}

        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard
            label="Latency"
            value={formatMs(result.total_latency_ms)}
            hint={`baseline ${formatMs(result.baseline_latency_ms)}`}
            icon={<Timer className="size-4" />}
            tone="accent"
          />
          <MetricCard
            label="Adaptive cost"
            value={formatUsd(result.estimated_cost_usd)}
            hint={`baseline ${formatUsd(result.baseline_cost_usd)}`}
            icon={<Coins className="size-4" />}
            tone="easy"
          />
          <MetricCard
            label="Confidence"
            value={formatScore(result.confidence_score)}
            hint={`verifier ${formatScore(verifierScore)}`}
            icon={<Gauge className="size-4" />}
            tone={result.confidence_passed ? 'easy' : 'highRisk'}
          />
          <MetricCard
            label="Tokens"
            value={formatTokens(result.total_tokens)}
            hint={`${result.node_timings.length} records · ${result.response_tier ?? '—'} tier`}
            icon={<Activity className="size-4" />}
            tone="moderate"
          />
        </div>

        {result.citations.length > 0 ? (
          <Card className="p-4">
            <SectionHeader
              title="Citations"
              description={result.citations.length === 1 ? '1 source' : `${result.citations.length} sources`}
              actions={
                <Badge tone="neutral">grounded</Badge>
              }
            />
            <div className="mt-3 space-y-2">
              {result.citations.map((citation, index) => (
                <div
                  key={citation.source_id ?? citation.title ?? citation.snippet ?? String(index)}
                  className="rounded-lg border border-line bg-background/40 p-2 text-xs leading-5"
                >
                  <p className="font-medium text-foreground">
                    {citation.title ?? citation.source ?? `Source ${index + 1}`}
                  </p>
                  {citation.snippet ? (
                    <p className="mt-1 text-muted-strong">
                      {truncateWords(citation.snippet)}
                    </p>
                  ) : null}
                  <div className="mt-1 flex items-center gap-2 text-[10px] text-muted">
                    <span>{citation.source_id ?? citation.source ?? '—'}</span>
                    {citation.score !== undefined ? (
                      <span className="font-mono">score {formatScore(citation.score)}</span>
                    ) : null}
                    {citation.url ? (
                      <a
                        href={citation.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="underline underline-offset-2 hover:text-accent"
                      >
                        open
                      </a>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        ) : null}

        <div className="mt-4 flex flex-wrap items-center gap-2 text-[11px] text-muted">
          <Badge tone="neutral">baseline {result.baseline_source}</Badge>
          <Badge tone="neutral">stop {result.stop_reason.replace(/_/g, ' ')}</Badge>
          <Badge tone={result.cache_hit ? 'success' : 'neutral'}>
            {result.cache_hit ? 'cache hit' : 'no cache'}
          </Badge>
          {savingsUnavailable ? (
            <span>Savings: N/A (degraded run)</span>
          ) : (
            <>
              <span>
                saved {formatUsd(result.cost_savings_usd)} ({formatPercent(result.cost_savings_pct)})
              </span>
              <span>·</span>
              <span>
                latency saved {formatMs(result.latency_savings_ms)} ({formatPercent(result.latency_savings_pct)})
              </span>
            </>
          )}
          <span>·</span>
          <span className="font-mono text-[10px]">{result.trace_id}</span>
        </div>
      </Card>

      <ResponseViewer result={result} />

      <div className="grid gap-4 xl:grid-cols-[1.2fr_0.8fr]">
        <PathwayGraph source={result} />
        <div className="space-y-4">
          <ConfidencePanel
            breakdown={result.confidence_breakdown}
            score={result.confidence_score}
            passed={result.confidence_passed}
          />
          <VerificationPanel verification={result.verification} />
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <NodeTimingTimeline
          timings={result.node_timings}
          totalLatencyMs={result.total_latency_ms}
        />
        <EscalationTimeline
          history={result.escalation_history}
          escalated={result.escalated}
          degraded={result.degraded}
          confidenceScore={result.confidence_score}
          confidenceThreshold={result.confidence_breakdown.threshold}
          stopReason={result.stop_reason}
        />
      </div>
    </div>
  )
}
