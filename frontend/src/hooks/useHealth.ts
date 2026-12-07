import { useQuery } from '@tanstack/react-query'

import { getHealth, queryKeys } from '@/api'
import { HEALTH_POLL_MS } from '@/lib/constants'

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => getHealth(signal),
    refetchInterval: HEALTH_POLL_MS,
    staleTime: HEALTH_POLL_MS,
    retry: 1,
  })
}
