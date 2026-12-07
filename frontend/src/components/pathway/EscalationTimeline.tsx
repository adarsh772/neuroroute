import { ArrowUpRight, GitBranch } from 'lucide-react'

import type { EscalationRecord } from '@/api/types'
import { Badge, Card, EmptyState, SectionHeader } from '@/components/ui/primitives'
import { formatDateTime, formatScore, formatTokens, formatUsd } from '@/lib/format'
import { getEscalationReasonLabel, getResponseTierLabel } from '@/lib/pathway'

export function EscalationTimeline({
  history,
  escalated,
  degraded = false,
  confidenceScore,
  confidenceThreshold,
  stopReason,
}: {
  history: EscalationRecord[]
  escalated: boolean
  degraded?: boolean
  confidenceScore?: number
  confidenceThreshold?: number
  stopReason?: string
}) {
  const degradedRun =
    degraded || stopReason === 'error_degraded' || stopReason === 'max_escalations'
  const belowThreshold =
    typeof confidenceScore === 'number' &&
    typeof confidenceThreshold === 'number' &&
    confidenceScore < confidenceThreshold
  const emptyDescription = degradedRun
    ? 'Execution ended in a degraded state; no escalation hop was recorded.'
    : belowThreshold
      ? 'Confidence stayed below the gate threshold; no escalation hop was recorded.'
      : 'The first pathway passed the confidence gate.'

  return (
    <Card className="p-4">
      <SectionHeader
        title="Escalation history"
        description="Confidence-gate decisions that moved the request to a stronger tier."
        actions={
          <Badge tone={degradedRun ? 'error' : escalated ? 'moderate' : 'neutral'}>
            {degradedRun
              ? 'Degraded'
              : escalated
                ? `${history.length} hop${history.length === 1 ? '' : 's'}`
                : 'No escalation'}
          </Badge>
        }
      />
      {history.length === 0 ? (
        <EmptyState
          className="mt-4 py-8"
          icon={<GitBranch className="size-4" />}
          title="No escalation hops"
          description={emptyDescription}
        />
      ) : (
        <div className="mt-4 space-y-3">
          {history.map((record, index) => (
            <div
              key={`${record.escalation_index}-${record.created_at}`}
              className="relative rounded-lg border border-moderate/20 bg-moderate/5 p-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="flex size-5 items-center justify-center rounded-full border border-moderate/30 bg-moderate/10 font-mono text-[10px] text-moderate">
                    {index + 1}
                  </span>
                  <span className="text-xs font-medium text-foreground">
                    {getResponseTierLabel(record.from_tier)}
                  </span>
                  <ArrowUpRight className="size-3.5 text-moderate" />
                  <span className="text-xs font-medium text-foreground">
                    {getResponseTierLabel(record.to_tier)}
                  </span>
                </div>
                <span className="font-mono text-[10px] text-muted">
                  {formatDateTime(record.created_at)}
                </span>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <Badge tone="warning">{getEscalationReasonLabel(record.reason)}</Badge>
                <span className="font-mono text-[10px] text-muted">
                  confidence {formatScore(record.confidence_score)}
                </span>
                <span className="font-mono text-[10px] text-muted">
                  {formatTokens(record.tokens_at_hop)} tok
                </span>
                <span className="font-mono text-[10px] text-muted">
                  {formatUsd(record.cost_usd_at_hop)}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  )
}
