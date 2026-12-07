import {
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'

import type { BenchmarkArmPoint } from '@/api/types'

const AXIS_STYLE = {
  fill: '#a1a1aa',
  fontSize: 11,
  fontFamily: 'JetBrains Mono Variable, monospace',
}

export function ParetoChart({
  ablations,
}: {
  ablations: Record<string, BenchmarkArmPoint>
}) {
  const points = Object.entries(ablations)
    .map(([name, payload]) => ({
      name,
      cost: Number(payload.avg_cost_usd ?? 0),
      accuracy: Number(payload.accuracy_pct ?? 0),
    }))
    .filter((point) => Number.isFinite(point.cost) && Number.isFinite(point.accuracy))

  if (points.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center rounded-lg border border-dashed border-line text-xs text-muted">
        No measured benchmark JSON yet
      </div>
    )
  }

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 8, right: 12, left: -8, bottom: 4 }}>
          <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
          <XAxis
            type="number"
            dataKey="cost"
            name="Cost / request"
            tick={AXIS_STYLE}
            tickLine={false}
            axisLine={{ stroke: '#27272a' }}
            tickFormatter={(value: number) => `$${value.toFixed(4)}`}
          />
          <YAxis
            type="number"
            dataKey="accuracy"
            name="Accuracy %"
            domain={[0, 100]}
            tick={AXIS_STYLE}
            tickLine={false}
            axisLine={{ stroke: '#27272a' }}
            tickFormatter={(value: number) => `${value}%`}
          />
          <ZAxis range={[80, 80]} />
          <RechartsTooltip
            cursor={{ strokeDasharray: '3 3' }}
            contentStyle={{
              background: '#17171b',
              border: '1px solid #27272a',
              borderRadius: 8,
              fontSize: 12,
            }}
            formatter={(value, name) =>
              name === 'Cost / request'
                ? `$${Number(value).toFixed(6)}`
                : `${Number(value).toFixed(2)}%`
            }
          />
          <Legend wrapperStyle={{ fontSize: 11, color: '#a1a1aa' }} />
          <Scatter name="Arms" data={points} fill="#3b82f6" fillOpacity={0.9} />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}
