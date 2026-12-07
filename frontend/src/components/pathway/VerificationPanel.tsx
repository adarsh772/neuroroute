import { BadgeCheck, ShieldQuestion } from 'lucide-react'

import type { Verification } from '@/api/types'
import { Badge, Card, EmptyState, SectionHeader } from '@/components/ui/primitives'
import { formatScore } from '@/lib/format'

export function VerificationPanel({
  verification,
}: {
  verification: Verification | null
}) {
  return (
    <Card className="p-4">
      <SectionHeader
        title="Verifier"
        description="Cross-model critique of the candidate answer."
        actions={
          verification ? (
            <Badge
              tone={
                verification.skipped
                  ? 'neutral'
                  : verification.verdict === 'pass'
                    ? 'success'
                    : verification.verdict === 'fail'
                      ? 'error'
                      : 'warning'
              }
            >
              {verification.skipped ? 'skipped' : verification.verdict}
            </Badge>
          ) : null
        }
      />
      {!verification ? (
        <EmptyState
          className="mt-4 py-8"
          icon={<ShieldQuestion className="size-4" />}
          title="No verifier result"
          description="This pathway did not require a verifier, or the verifier was unavailable."
        />
      ) : (
        <div className="mt-4 space-y-3">
          {verification.skipped ? (
            <p className="rounded-md border border-line bg-background/40 p-2 text-xs leading-5 text-muted">
              Verification was skipped because no candidate answer was produced.
            </p>
          ) : null}
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="accent">
              <BadgeCheck className="size-3" />
              score {formatScore(verification.score)}
            </Badge>
            {verification.model ? (
              <span className="font-mono text-[10px] text-muted">{verification.model}</span>
            ) : null}
          </div>
          {verification.issues.length > 0 ? (
            <div>
              <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
                Issues
              </p>
              <ul className="mt-1.5 space-y-1 text-xs leading-5 text-muted-strong">
                {verification.issues.map((issue) => (
                  <li key={issue} className="rounded-md border border-moderate/20 bg-moderate/5 px-2 py-1">
                    {issue}
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="text-xs text-easy">No verifier issues reported.</p>
          )}
          {verification.critique ? (
            <div>
              <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
                Critique
              </p>
              <p className="mt-1 text-xs leading-5 text-muted-strong">
                {verification.critique}
              </p>
            </div>
          ) : null}
          {verification.error ? (
            <p className="rounded-md border border-high-risk/30 bg-high-risk/5 p-2 text-xs text-high-risk">
              {verification.error}
            </p>
          ) : null}
        </div>
      )}
    </Card>
  )
}
