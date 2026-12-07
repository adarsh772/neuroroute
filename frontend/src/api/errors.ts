import type { ErrorDetail, ErrorEnvelope } from './types'

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: unknown
  readonly requestId: string | null
  readonly retryAfterS: number | null

  constructor(options: {
    status: number
    code: string
    message: string
    details?: unknown
    requestId?: string | null
    retryAfterS?: number | null
  }) {
    super(options.message)
    this.name = 'ApiError'
    this.status = options.status
    this.code = options.code
    this.details = options.details ?? null
    this.requestId = options.requestId ?? null
    this.retryAfterS = options.retryAfterS ?? null
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError
}

export function isErrorEnvelope(value: unknown): value is ErrorEnvelope {
  if (typeof value !== 'object' || value === null) {
    return false
  }
  const candidate = value as { error?: unknown }
  if (typeof candidate.error !== 'object' || candidate.error === null) {
    return false
  }
  const detail = candidate.error as Partial<ErrorDetail>
  return typeof detail.code === 'string' && typeof detail.message === 'string'
}

export function getRetryAfterS(details: unknown): number | null {
  if (typeof details !== 'object' || details === null) {
    return null
  }
  const value = (details as { retry_after_s?: unknown }).retry_after_s
  if (typeof value === 'number' && Number.isFinite(value) && value >= 0) {
    return value
  }
  return null
}

export function getErrorMessage(error: unknown): string {
  if (isApiError(error)) {
    return error.message
  }
  if (error instanceof Error) {
    return error.message
  }
  return 'An unexpected error occurred.'
}

export function getValidationDetails(error: unknown): unknown[] {
  if (!isApiError(error) || !Array.isArray(error.details)) {
    return []
  }
  return error.details
}
