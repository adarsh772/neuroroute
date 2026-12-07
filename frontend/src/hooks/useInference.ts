import { useMutation, useQueryClient } from '@tanstack/react-query'

import { compare, infer } from '@/api'
import type {
  CompareRequest,
  CompareResponse,
  InferenceRequest,
  InferenceResponse,
} from '@/api/types'

interface MutationVariables<TPayload> {
  payload: TPayload
  signal?: AbortSignal
}

function useInvalidateInferenceQueries() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['metrics'] })
    void queryClient.invalidateQueries({ queryKey: ['traces'] })
  }
}

export function useInfer() {
  const invalidate = useInvalidateInferenceQueries()
  return useMutation<InferenceResponse, unknown, MutationVariables<InferenceRequest>>({
    mutationFn: ({ payload, signal }) => infer(payload, signal),
    onSuccess: invalidate,
  })
}

export function useCompare() {
  const invalidate = useInvalidateInferenceQueries()
  return useMutation<CompareResponse, unknown, MutationVariables<CompareRequest>>({
    mutationFn: ({ payload, signal }) => compare(payload, signal),
    onSuccess: invalidate,
  })
}
