import { request } from './client'
import type {
  TraceDetail,
  TraceListParams,
  TraceListResponse,
} from './types'

export function listTraces(
  params: TraceListParams = {},
  signal?: AbortSignal,
): Promise<TraceListResponse> {
  return request<TraceListResponse>('/traces', {
    query: {
      limit: params.limit,
      offset: params.offset,
      complexity_tier: params.complexity_tier ?? undefined,
      escalated: params.escalated ?? undefined,
      start: params.start ?? undefined,
      end: params.end ?? undefined,
    },
    signal,
  })
}

export function getTrace(
  traceId: string,
  signal?: AbortSignal,
): Promise<TraceDetail> {
  return request<TraceDetail>(`/traces/${encodeURIComponent(traceId)}`, {
    signal,
  })
}
