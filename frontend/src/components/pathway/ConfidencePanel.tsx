import { CheckCircle2, ShieldAlert, ShieldCheck } from 'lucide-react'

import type { ConfidenceBreakdown } from '@/api/types'
import { Badge, Card, ProgressBar, SectionHeader } from '@/components/ui/primitives'
import { formatPercent, formatScore } from '@/lib/format'

export function ConfidencePanel({
  breakdown,
  score,
  passed,
}: {
  breakdown: ConfidenceBreakdown
  score: number
  passed: boolean
}) {
  const threshold = breakdown.threshold ?? 0
  const checks = Object.entries(breakdown.checks ?? {})
  const reasons = breakdown.reasons ?? []
  const caps = breakdown.caps_applied ?? []
  const hedging = breakdown.hedging_flags ?? []

  return (
    <Card className="p-4">
      <SectionHeader
        title="Confidence gate"
        description="Final confidence is a blend of verifier score, structural checks, grounding, and penalties."
        actions={
          <Badge tone={passed ? 'success' : 'error'}>
            {passed ? <ShieldCheck className="size-3" /> : <ShieldAlert className="size-3" />}
            {passed ? 'Passed' : 'Below gate'}
          </Badge>
        }
      />

      <div className="mt-4 grid gap-4 sm:grid-cols-[1fr_1.4fr]">
        <div className="rounded-lg border border-line bg-background/40 p-3">
          <div className="flex items-end justify-between">
            <span className="font-mono text-3xl font-semibold text-foreground">
              {formatScore(score)}
            </span>
            <span className="font-mono text-[10px] text-muted">
              threshold {formatScore(threshold)}
            </span>
          </div>
          <ProgressBar
            value={Math.min(100, Math.max(0, (score / Math.max(threshold, 0.01)) * 100))}
            tone={passed ? 'easy' : 'highRisk'}
            className="mt-3"
          />
          <div className="mt-3 grid grid-cols-2 gap-2 text-[10px] text-muted">
            <span>verifier {formatScore(breakdown.verifier_score)}</span>
            <span>structural {formatPercent(breakdown.structural_score * 100)}</span>
            <span>hedging −{formatScore(breakdown.hedging_penalty)}</span>
            <span>grounding +{formatScore(breakdown.grounding_bonus)}</span>
            <span>signal −{formatScore(breakdown.signal_penalty)}</span>
            <span>degraded {breakdown.degraded ? 'yes' : 'no'}</span>
          </div>
        </div>

        <div className="space-y-3">
          {checks.length > 0 ? (
            <div>
              <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
                Structural checks
              </p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {checks.map(([name, value]) => (
                  <span
                    key={name}
                    className={`inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 font-mono text-[10px] ${
                      value
                        ? 'border-easy/20 bg-easy/5 text-easy'
                        : 'border-high-risk/20 bg-high-risk/5 text-high-risk'
                    }`}
                  >
                    {value ? <CheckCircle2 className="size-2.5" /> : null}
                    {name}
                  </span>
                ))}
              </div>
            </div>
          ) : null}

          {reasons.length > 0 ? (
            <div>
              <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
                Signals
              </p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {reasons.map((reason) => (
                  <Badge key={reason} tone="neutral">
                    {reason.replaceAll('_', ' ')}
                  </Badge>
                ))}
              </div>
            </div>
          ) : null}

          {hedging.length > 0 || caps.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {hedging.map((flag) => (
                <Badge key={flag} tone="warning">
                  hedge: {flag}
                </Badge>
              ))}
              {caps.map((cap) => (
                <Badge key={cap} tone="error">
                  cap: {cap.replaceAll('_', ' ')}
                </Badge>
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </Card>
  )
}
