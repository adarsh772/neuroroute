import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { formatMs, formatUsd } from '@/lib/format'

const AXIS_STYLE = {
  fill: '#a1a1aa',
  fontSize: 11,
  fontFamily: 'JetBrains Mono Variable, monospace',
}

export function BenchmarkComparisonChart({
  fixedCost,
  adaptiveCost,
  fixedLatency,
  adaptiveLatency,
}: {
  fixedCost: number
  adaptiveCost: number
  fixedLatency: number
  adaptiveLatency: number
}) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <ComparisonBars
        title="Cost"
        fixed={fixedCost}
        adaptive={adaptiveCost}
        formatter={formatUsd}
      />
      <ComparisonBars
        title="Latency"
        fixed={fixedLatency}
        adaptive={adaptiveLatency}
        formatter={formatMs}
      />
    </div>
  )
}

function ComparisonBars({
  title,
  fixed,
  adaptive,
  formatter,
}: {
  title: string
  fixed: number
  adaptive: number
  formatter: (value: number) => string
}) {
  const data = [
    { name: 'Fixed large', value: fixed, color: '#71717a' },
    { name: 'Adaptive', value: adaptive, color: '#3b82f6' },
  ]

  return (
    <div className="rounded-lg border border-line bg-background/40 p-3">
      <p className="mb-2 text-[11px] font-medium uppercase tracking-[0.08em] text-muted">
        {title}
      </p>
      <div className="h-44 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid stroke="#27272a" strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="name" tick={AXIS_STYLE} axisLine={false} tickLine={false} />
            <YAxis
              tick={AXIS_STYLE}
              axisLine={false}
              tickLine={false}
              width={52}
              tickFormatter={(value: number) => formatter(value)}
            />
            <RechartsTooltip
              cursor={{ fill: 'rgba(39,39,42,0.35)' }}
              contentStyle={{
                background: '#17171b',
                border: '1px solid #27272a',
                borderRadius: 8,
                fontSize: 12,
              }}
              formatter={(value) => [formatter(Number(value)), title]}
            />
            <Bar dataKey="value" radius={[4, 4, 0, 0]} maxBarSize={64}>
              {data.map((item) => (
                <Cell key={item.name} fill={item.color} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
