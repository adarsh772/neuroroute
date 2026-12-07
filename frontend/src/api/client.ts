import { ApiError, getRetryAfterS, isErrorEnvelope } from './errors'
import type { ApiQuery } from './types'

function normalizeBaseUrl(value: string | undefined): string {
  const trimmed = value?.trim().replace(/\/+$/, '')
  if (!trimmed) {
    return ''
  }
  try {
    const url = new URL(trimmed)
    if (!url.pathname || url.pathname === '/') {
      return `${url.origin}/api/v1`
    }
  } catch {
    // Relative or non-absolute values pass through unchanged.
  }
  return trimmed
}

const configuredBaseUrl = normalizeBaseUrl(
  import.meta.env.VITE_API_URL ?? import.meta.env.VITE_API_BASE_URL,
)
export const API_BASE_URL =
  configuredBaseUrl || 'http://localhost:8000/api/v1'

const parsedRequestTimeout = Number(
  import.meta.env.VITE_REQUEST_TIMEOUT_MS ?? '60000',
)
export const DEFAULT_TIMEOUT_MS = Number.isFinite(parsedRequestTimeout)
  ? Math.max(1_000, parsedRequestTimeout)
  : 60_000

const parsedBenchmarkTimeout = Number(
  import.meta.env.VITE_BENCHMARK_TIMEOUT_MS ?? '600000',
)
export const BENCHMARK_TIMEOUT_MS = Number.isFinite(parsedBenchmarkTimeout)
  ? Math.max(30_000, parsedBenchmarkTimeout)
  : 600_000

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  query?: ApiQuery
  signal?: AbortSignal
  timeoutMs?: number
  headers?: Record<string, string>
}

function buildUrl(path: string, query?: ApiQuery): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  const url = new URL(`${API_BASE_URL}${normalizedPath}`)
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === '') {
        continue
      }
      url.searchParams.set(key, String(value))
    }
  }
  return url.toString()
}

function newRequestId(): string | null {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return null
}

async function parseJson(text: string): Promise<unknown> {
  if (!text) {
    return undefined
  }
  try {
    return JSON.parse(text) as unknown
  } catch {
    return undefined
  }
}

export async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const controller = new AbortController()
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS
  let timedOut = false

  const timeout = window.setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)

  const onExternalAbort = () => controller.abort()
  options.signal?.addEventListener('abort', onExternalAbort, { once: true })

  const requestId = newRequestId()
  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...options.headers,
  }
  if (requestId) {
    headers['X-Request-ID'] = requestId
  }

  let body: string | undefined
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.body)
  }

  try {
    const response = await fetch(buildUrl(path, options.query), {
      method: options.method ?? 'GET',
      headers,
      body,
      signal: controller.signal,
      credentials: 'same-origin',
    })

    const text = await response.text()
    const payload = await parseJson(text)

    if (!response.ok) {
      if (isErrorEnvelope(payload)) {
        const detail = payload.error
        throw new ApiError({
          status: response.status,
          code: detail.code,
          message: detail.message,
          details: detail.details,
          requestId: detail.request_id,
          retryAfterS: getRetryAfterS(detail.details),
        })
      }

      throw new ApiError({
        status: response.status,
        code: 'http_error',
        message: `Request failed with HTTP ${response.status}`,
        requestId: response.headers.get('X-Request-ID'),
      })
    }

    if (payload === undefined) {
      throw new ApiError({
        status: response.status,
        code: 'invalid_response',
        message: 'The server returned an empty or non-JSON response.',
      })
    }

    return payload as T
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }
    if (timedOut) {
      throw new ApiError({
        status: 0,
        code: 'request_timeout',
        message: `Request timed out after ${Math.round(timeoutMs / 1000)}s.`,
      })
    }
    if (options.signal?.aborted) {
      throw new ApiError({
        status: 0,
        code: 'request_aborted',
        message: 'Request was cancelled.',
      })
    }
    throw new ApiError({
      status: 0,
      code: 'network_error',
      message:
        error instanceof Error
          ? `Could not reach the NeuroRoute API: ${error.message}`
          : 'Could not reach the NeuroRoute API.',
    })
  } finally {
    window.clearTimeout(timeout)
    options.signal?.removeEventListener('abort', onExternalAbort)
  }
}
