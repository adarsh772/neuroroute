import { request } from './client'
import type {
  CompareRequest,
  CompareResponse,
  InferenceRequest,
  InferenceResponse,
} from './types'

export function infer(
  payload: InferenceRequest,
  signal?: AbortSignal,
): Promise<InferenceResponse> {
  return request<InferenceResponse>('/infer', {
    method: 'POST',
    body: payload,
    signal,
  })
}

export function compare(
  payload: CompareRequest,
  signal?: AbortSignal,
): Promise<CompareResponse> {
  return request<CompareResponse>('/compare', {
    method: 'POST',
    body: payload,
    signal,
  })
}
