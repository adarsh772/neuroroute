import { request } from './client'
import type { MetricsParams, MetricsResponse } from './types'

export function getMetrics(
  params: MetricsParams = {},
  signal?: AbortSignal,
): Promise<MetricsResponse> {
  return request<MetricsResponse>('/metrics', {
    query: {
      start: params.start ?? undefined,
      end: params.end ?? undefined,
    },
    signal,
  })
}
