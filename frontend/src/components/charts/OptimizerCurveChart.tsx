import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts'

import type { OptimizerCurveRound } from '@/api/types'

const AXIS_STYLE = {
  fill: '#a1a1aa',
  fontSize: 11,
  fontFamily: 'JetBrains Mono Variable, monospace',
}

export function OptimizerCurveChart({ rounds }: { rounds: OptimizerCurveRound[] }) {
  if (rounds.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center rounded-lg border border-dashed border-line text-xs text-muted">
        No optimizer curve yet
      </div>
    )
  }

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={rounds} margin={{ top: 8, right: 12, left: -8, bottom: 4 }}>
          <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
          <XAxis
            dataKey="round"
            tick={AXIS_STYLE}
            tickLine={false}
            axisLine={{ stroke: '#27272a' }}
            tickFormatter={(value: number) => `R${value}`}
          />
          <YAxis
            yAxisId="cost"
            tick={AXIS_STYLE}
            tickLine={false}
            axisLine={{ stroke: '#27272a' }}
            tickFormatter={(value: number) => `$${value.toFixed(4)}`}
          />
          <YAxis
            yAxisId="accuracy"
            orientation="right"
            domain={[0, 100]}
            tick={AXIS_STYLE}
            tickLine={false}
            axisLine={{ stroke: '#27272a' }}
            tickFormatter={(value: number) => `${value}%`}
          />
          <RechartsTooltip
            contentStyle={{
              background: '#17171b',
              border: '1px solid #27272a',
              borderRadius: 8,
              fontSize: 12,
            }}
            itemStyle={{ color: '#fafafa' }}
          />
          <Legend wrapperStyle={{ fontSize: 11, color: '#a1a1aa' }} />
          <Line
            yAxisId="cost"
            type="monotone"
            dataKey="avg_cost_usd"
            name="Cost / request"
            stroke="#3b82f6"
            strokeWidth={2}
            dot={{ r: 3 }}
          />
          <Line
            yAxisId="accuracy"
            type="monotone"
            dataKey="accuracy_pct"
            name="Accuracy %"
            stroke="#22c55e"
            strokeWidth={2}
            dot={{ r: 3 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
