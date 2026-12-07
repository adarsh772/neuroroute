import { useQuery } from '@tanstack/react-query'

import { getMetrics, queryKeys } from '@/api'
import type { MetricsParams } from '@/api/types'

export function useMetrics(params: MetricsParams) {
  return useQuery({
    queryKey: queryKeys.metrics(params),
    queryFn: ({ signal }) => getMetrics(params, signal),
    staleTime: 15_000,
    retry: 1,
  })
}
