import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { getLatestBenchmarkResults, queryKeys, runBenchmark } from '@/api'
import type { BenchmarkRunRequest, BenchmarkRunResponse } from '@/api/types'

interface BenchmarkVariables {
  payload: BenchmarkRunRequest
  signal?: AbortSignal
}

export function useLatestBenchmarkResults() {
  return useQuery({
    queryKey: queryKeys.latestBenchmarkResults,
    queryFn: ({ signal }) => getLatestBenchmarkResults(signal),
    staleTime: 30_000,
    retry: 1,
  })
}

export function useBenchmark() {
  const queryClient = useQueryClient()
  return useMutation<BenchmarkRunResponse, unknown, BenchmarkVariables>({
    mutationFn: ({ payload, signal }) => runBenchmark(payload, signal),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['metrics'] })
      void queryClient.invalidateQueries({ queryKey: ['traces'] })
    },
    retry: false,
  })
}
