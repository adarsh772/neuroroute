import type { CalibrationParams, MetricsParams, TraceListParams } from './types'

export const queryKeys = {
  health: ['health'] as const,
  metrics: (params: MetricsParams) => ['metrics', params] as const,
  calibration: (params: CalibrationParams) => ['calibration', params] as const,
  traces: (params: TraceListParams) => ['traces', params] as const,
  trace: (traceId: string) => ['trace', traceId] as const,
  benchmark: ['benchmark'] as const,
  latestBenchmarkResults: ['benchmark', 'latest-results'] as const,
  policy: ['optimizer', 'policy'] as const,
  optimizerCurve: ['optimizer', 'curve'] as const,
}
