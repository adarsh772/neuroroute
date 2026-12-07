import { BENCHMARK_TIMEOUT_MS, request } from './client'
import type {
  BenchmarkRunRequest,
  BenchmarkRunResponse,
  LatestBenchmarkResults,
} from './types'

export function runBenchmark(
  payload: BenchmarkRunRequest,
  signal?: AbortSignal,
): Promise<BenchmarkRunResponse> {
  return request<BenchmarkRunResponse>('/benchmark/run', {
    method: 'POST',
    body: payload,
    signal,
    timeoutMs: BENCHMARK_TIMEOUT_MS,
  })
}

export function getLatestBenchmarkResults(
  signal?: AbortSignal,
): Promise<LatestBenchmarkResults> {
  return request<LatestBenchmarkResults>('/benchmark/latest-results', { signal })
}
