import { CheckCircle2, Clock3, Fingerprint, Gauge, Layers3, Timer, TriangleAlert } from 'lucide-react'

import type { TraceDetail } from '@/api/types'
import {
  Badge,
  Card,
  CopyButton,
  JsonViewer,
  MetricCard,
  SectionHeader,
} from '@/components/ui/primitives'
import { ConfidencePanel } from '@/components/pathway/ConfidencePanel'
import { EscalationTimeline } from '@/components/pathway/EscalationTimeline'
import { NodeTimingTimeline } from '@/components/pathway/NodeTimingTimeline'
import { PathwayGraph } from '@/components/pathway/PathwayGraph'
import { VerificationPanel } from '@/components/pathway/VerificationPanel'
import {
  formatDateTime,
  formatMs,
  formatPercent,
  formatScore,
  formatTokens,
  formatUsd,
} from '@/lib/format'
import { getResponseTierLabel, getTierMeta, getVerifierScore } from '@/lib/pathway'

export function TraceDetailPanel({ trace }: { trace: TraceDetail }) {
  const tier = getTierMeta(trace.complexity_tier)
  const verifierScore = getVerifierScore(trace)
  const savings = trace.baseline_cost_usd - trace.estimated_cost_usd
  const savingsUnavailable =
    !trace.cache_hit &&
    (trace.stop_reason === 'error_degraded' ||
      trace.degraded ||
      (trace.total_tokens === 0 && trace.degradation_reasons.length > 0))

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={trace.complexity_tier === 'easy' ? 'easy' : trace.complexity_tier === 'moderate' ? 'moderate' : 'highRisk'}>
          {tier.label}
        </Badge>
        <Badge tone={trace.confidence_passed ? 'success' : 'error'}>
          confidence {formatScore(trace.confidence_score)}
        </Badge>
        <Badge tone="neutral">{getResponseTierLabel(trace.response_tier)} tier</Badge>
        {trace.escalated ? <Badge tone="warning">escalated ×{trace.escalation_count}</Badge> : null}
        {trace.degraded ? <Badge tone="error">degraded</Badge> : null}
        <CopyButton value={JSON.stringify(trace, null, 2)} label="Copy trace" />
      </div>

      {trace.degraded && trace.degradation_reasons.length > 0 ? (
        <div className="flex items-start gap-2 rounded-lg border border-high-risk/30 bg-high-risk/5 p-3 text-xs leading-5 text-high-risk">
          <TriangleAlert className="mt-0.5 size-3.5 shrink-0" />
          <span>{trace.degradation_reasons.join(', ')}</span>
        </div>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Latency"
          value={formatMs(trace.total_latency_ms)}
          hint={`baseline ${formatMs(trace.baseline_latency_ms)}`}
          icon={<Timer className="size-4" />}
          tone="accent"
        />
        <MetricCard
          label="Cost"
          value={formatUsd(trace.estimated_cost_usd)}
          hint={`${formatUsd(savings)} saved vs baseline`}
          icon={<Layers3 className="size-4" />}
          tone="easy"
        />
        <MetricCard
          label="Confidence"
          value={formatScore(trace.confidence_score)}
          hint={`verifier ${formatScore(verifierScore)}`}
          icon={<Gauge className="size-4" />}
          tone={trace.confidence_passed ? 'easy' : 'highRisk'}
        />
        <MetricCard
          label="Tokens"
          value={formatTokens(trace.total_tokens)}
          hint={`${trace.executed_pathway.length} executed nodes`}
          icon={<Clock3 className="size-4" />}
          tone="moderate"
        />
      </div>

      <Card className="p-4">
        <SectionHeader
          title="Prompt & response"
          description="The original request and the persisted final answer."
          actions={
            <Badge tone="neutral">
              <CheckCircle2 className="size-3" />
              {trace.executed_pathway.length} nodes
            </Badge>
          }
        />
        <div className="mt-3 grid gap-3 lg:grid-cols-2">
          <div className="rounded-lg border border-line bg-background/40 p-3">
            <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
              Prompt
            </p>
            <p className="mt-1.5 whitespace-pre-wrap text-xs leading-6 text-muted-strong">
              {trace.prompt}
            </p>
          </div>
          <div className="rounded-lg border border-line bg-background/40 p-3">
            <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
              Final response
            </p>
            <p className="mt-1.5 whitespace-pre-wrap text-xs leading-6 text-muted-strong">
              {trace.final_response || '—'}
            </p>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap gap-3 text-[10px] text-muted">
          <span className="flex items-center gap-1">
            <Fingerprint className="size-3" />
            <span className="font-mono">{trace.trace_id}</span>
          </span>
          <span>created {formatDateTime(trace.created_at)}</span>
          <span>baseline {trace.baseline_source}</span>
          <span>
            cost savings{' '}
            {savingsUnavailable
              ? 'N/A (degraded run)'
              : formatPercent(trace.baseline_cost_usd > 0 ? (savings / trace.baseline_cost_usd) * 100 : 0)}
          </span>
        </div>
      </Card>

      <PathwayGraph source={trace} />

      <div className="grid gap-4 xl:grid-cols-[1.2fr_0.8fr]">
        <NodeTimingTimeline
          timings={trace.node_timings}
          totalLatencyMs={trace.total_latency_ms}
        />
        <div className="space-y-4">
          <ConfidencePanel
            breakdown={trace.confidence_breakdown}
            score={trace.confidence_score}
            passed={trace.confidence_passed}
          />
          <VerificationPanel verification={trace.verification} />
        </div>
      </div>

      <EscalationTimeline
        history={trace.escalation_history}
        escalated={trace.escalated}
        degraded={trace.degraded}
        confidenceScore={trace.confidence_score}
        confidenceThreshold={trace.confidence_breakdown.threshold}
        stopReason={trace.stop_reason}
      />

      <Card className="p-4">
        <SectionHeader
          title="Raw trace"
          description="Complete persisted trace record, including node timings and metadata."
        />
        <div className="mt-3">
          <JsonViewer value={trace} />
        </div>
      </Card>
    </div>
  )
}
