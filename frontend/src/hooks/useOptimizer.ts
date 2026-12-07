import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  getOptimizerCurve,
  getPolicy,
  queryKeys,
  retrainPolicy,
  rollbackPolicy,
} from '@/api'
import type { RetrainRequest, RollbackRequest } from '@/api/types'

export function usePolicy() {
  return useQuery({
    queryKey: queryKeys.policy,
    queryFn: ({ signal }) => getPolicy(signal),
    staleTime: 15_000,
    retry: 1,
  })
}

export function useRetrainPolicy() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: RetrainRequest) => retrainPolicy(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.policy })
      void queryClient.invalidateQueries({ queryKey: queryKeys.optimizerCurve })
    },
    retry: false,
  })
}

export function useRollbackPolicy() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: RollbackRequest) => rollbackPolicy(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.policy })
    },
    retry: false,
  })
}

export function useOptimizerCurve() {
  return useQuery({
    queryKey: queryKeys.optimizerCurve,
    queryFn: ({ signal }) => getOptimizerCurve(signal),
    staleTime: 30_000,
    retry: 1,
  })
}
