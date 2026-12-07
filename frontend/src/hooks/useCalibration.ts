import { useQuery } from '@tanstack/react-query'

import { getCalibration, queryKeys } from '@/api'
import type { CalibrationParams } from '@/api/types'

export function useCalibration(params: CalibrationParams = {}) {
  return useQuery({
    queryKey: queryKeys.calibration(params),
    queryFn: ({ signal }) => getCalibration(params, signal),
    staleTime: 30_000,
    retry: 1,
  })
}
