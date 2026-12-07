import {
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
} from 'recharts'

import type { ComplexityTier } from '@/api/types'
import { TIER_META, TIER_ORDER } from '@/lib/constants'

export function TierDistributionChart({
  counts,
}: {
  counts: Record<ComplexityTier, number>
}) {
  const data = TIER_ORDER.map((tier) => ({
    name: TIER_META[tier].label,
    tier,
    value: counts[tier],
    color: TIER_META[tier].hex,
  })).filter((item) => item.value > 0)

  if (data.length === 0) {
    return (
      <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-line text-xs text-muted">
        No tier data yet
      </div>
    )
  }

  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={data}
            dataKey="value"
            nameKey="name"
            innerRadius={58}
            outerRadius={84}
            paddingAngle={3}
            stroke="none"
          >
            {data.map((item) => (
              <Cell key={item.tier} fill={item.color} />
            ))}
          </Pie>
          <RechartsTooltip
            contentStyle={{
              background: '#17171b',
              border: '1px solid #27272a',
              borderRadius: 8,
              fontSize: 12,
            }}
            itemStyle={{ color: '#fafafa' }}
            formatter={(value) => [String(value), 'Requests']}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  )
}
