import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { listTraces, queryKeys } from '@/api'
import type { TraceListParams } from '@/api/types'

export function useTraces(params: TraceListParams) {
  return useQuery({
    queryKey: queryKeys.traces(params),
    queryFn: ({ signal }) => listTraces(params, signal),
    placeholderData: keepPreviousData,
    staleTime: 10_000,
    retry: 1,
  })
}
