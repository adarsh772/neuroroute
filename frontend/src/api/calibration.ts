import { request } from './client'
import type { CalibrationParams, CalibrationResponse } from './types'

export function getCalibration(
  params: CalibrationParams = {},
  signal?: AbortSignal,
): Promise<CalibrationResponse> {
  return request<CalibrationResponse>('/calibration', {
    query: {
      start: params.start ?? undefined,
      end: params.end ?? undefined,
      bins: params.bins,
    },
    signal,
  })
}
