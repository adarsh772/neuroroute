import { request } from './client'
import type {
  OptimizerCurveResponse,
  PolicyResponse,
  RetrainRequest,
  RetrainResponse,
  RollbackRequest,
} from './types'

export function getPolicy(signal?: AbortSignal): Promise<PolicyResponse> {
  return request<PolicyResponse>('/optimizer/policy', { signal })
}

export function retrainPolicy(
  payload: RetrainRequest = {},
  signal?: AbortSignal,
): Promise<RetrainResponse> {
  return request<RetrainResponse>('/optimizer/retrain', {
    method: 'POST',
    body: payload,
    signal,
  })
}

export function rollbackPolicy(
  payload: RollbackRequest,
  signal?: AbortSignal,
): Promise<PolicyResponse> {
  return request<PolicyResponse>('/optimizer/rollback', {
    method: 'POST',
    body: payload,
    signal,
  })
}

export function getOptimizerCurve(
  signal?: AbortSignal,
): Promise<OptimizerCurveResponse> {
  return request<OptimizerCurveResponse>('/optimizer/curve', { signal })
}
