import { Layers3 } from 'lucide-react'

import type { MetricsResponse } from '@/api/types'
import { Badge, Card, SectionHeader } from '@/components/ui/primitives'
import { TierDistributionChart } from '@/components/charts/TierDistributionChart'
import { TIER_META, TIER_ORDER } from '@/lib/constants'
import { formatRatePercent } from '@/lib/format'
import { normalizeTierCounts } from '@/lib/pathway'

export function TierBreakdown({ metrics }: { metrics: MetricsResponse }) {
  const counts = normalizeTierCounts(metrics.tier_counts)
  const total = TIER_ORDER.reduce((sum, tier) => sum + counts[tier], 0)

  return (
    <Card className="p-4">
      <SectionHeader
        title="Tier distribution"
        description="How the estimator classified persisted requests."
        actions={
          <Badge tone="neutral">
            <Layers3 className="size-3" />
            {total} requests
          </Badge>
        }
      />
      <div className="mt-3 grid gap-4 md:grid-cols-[0.9fr_1.1fr] md:items-center">
        <TierDistributionChart counts={counts} />
        <div className="space-y-2">
          {TIER_ORDER.map((tier) => {
            const meta = TIER_META[tier]
            const value = counts[tier]
            const pct = total > 0 ? value / total : 0
            return (
              <div
                key={tier}
                className="rounded-lg border border-line bg-background/40 p-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-xs text-foreground">
                    <span className={`size-2 rounded-full ${meta.dotClass}`} />
                    {meta.label}
                  </span>
                  <span className="font-mono text-xs text-muted-strong">{value}</span>
                </div>
                <div className="mt-1.5 flex items-center justify-between text-[10px] text-muted">
                  <span>{meta.description}</span>
                  <span className="font-mono">{formatRatePercent(pct, 0)}</span>
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </Card>
  )
}
