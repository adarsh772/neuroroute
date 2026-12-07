import {
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'

import type { CalibrationBin } from '@/api/types'
import { formatPercent } from '@/lib/format'

const AXIS_STYLE = {
  fill: '#a1a1aa',
  fontSize: 11,
  fontFamily: 'JetBrains Mono Variable, monospace',
}

export function CalibrationChart({ curve }: { curve: CalibrationBin[] }) {
  const points = curve
    .filter((bin) => (bin.count ?? 0) > 0)
    .map((bin, index) => ({
      x: Number(
        bin.avg_confidence ??
          (bin.lower !== undefined && bin.upper !== undefined
            ? (bin.lower + bin.upper) / 2
            : 0),
      ),
      y: Number(bin.accuracy ?? 0),
      count: Number(bin.count ?? 0),
      label: `bin ${index + 1}`,
    }))

  if (points.length === 0) {
    return (
      <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-line text-xs text-muted">
        No calibration data yet
      </div>
    )
  }

  return (
    <div className="h-60 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 8, right: 12, left: -8, bottom: 4 }}>
          <CartesianGrid stroke="#27272a" strokeDasharray="3 3" />
          <XAxis
            type="number"
            dataKey="x"
            domain={[0, 1]}
            tick={AXIS_STYLE}
            tickLine={false}
            axisLine={{ stroke: '#27272a' }}
            tickFormatter={(value: number) => formatPercent(value * 100, 0)}
            label={{
              value: 'confidence',
              position: 'insideBottom',
              offset: -2,
              fill: '#71717a',
              fontSize: 10,
            }}
          />
          <YAxis
            type="number"
            dataKey="y"
            domain={[0, 1]}
            tick={AXIS_STYLE}
            tickLine={false}
            axisLine={{ stroke: '#27272a' }}
            tickFormatter={(value: number) => formatPercent(value * 100, 0)}
          />
          <ZAxis type="number" dataKey="count" range={[40, 260]} />
          <ReferenceLine
            segment={[
              { x: 0, y: 0 },
              { x: 1, y: 1 },
            ]}
            stroke="#52525b"
            strokeDasharray="4 4"
          />
          <RechartsTooltip
            cursor={{ strokeDasharray: '3 3' }}
            contentStyle={{
              background: '#17171b',
              border: '1px solid #27272a',
              borderRadius: 8,
              fontSize: 12,
            }}
            itemStyle={{ color: '#fafafa' }}
          />
          <Scatter data={points} fill="#3b82f6" fillOpacity={0.85} />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}
