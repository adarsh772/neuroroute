import { describe, expect, it } from 'vitest'

import {
  ApiError,
  getRetryAfterS,
  isApiError,
  isErrorEnvelope,
} from './errors'

describe('API errors', () => {
  it('recognizes the structured error envelope', () => {
    expect(
      isErrorEnvelope({
        error: {
          code: 'rate_limited',
          message: 'Too many requests',
          details: { retry_after_s: 3 },
          request_id: 'req-1',
        },
      }),
    ).toBe(true)
    expect(isErrorEnvelope({ detail: 'not found' })).toBe(false)
  })

  it('reads retry_after_s from details', () => {
    expect(getRetryAfterS({ retry_after_s: 12 })).toBe(12)
    expect(getRetryAfterS({ retry_after_s: -1 })).toBeNull()
    expect(getRetryAfterS(null)).toBeNull()
  })

  it('exposes ApiError metadata', () => {
    const error = new ApiError({
      status: 429,
      code: 'rate_limited',
      message: 'Too many requests',
      requestId: 'req-2',
      retryAfterS: 5,
    })
    expect(isApiError(error)).toBe(true)
    expect(error.status).toBe(429)
    expect(error.retryAfterS).toBe(5)
  })
})
