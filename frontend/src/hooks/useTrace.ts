import { useQuery } from '@tanstack/react-query'

import { getTrace, isApiError, queryKeys } from '@/api'

export function useTrace(traceId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.trace(traceId ?? ''),
    queryFn: ({ signal }) => getTrace(traceId as string, signal),
    enabled: Boolean(traceId),
    staleTime: 30_000,
    retry: (failureCount, error) => {
      if (isApiError(error) && error.status === 404) {
        return false
      }
      return failureCount < 1
    },
  })
}
