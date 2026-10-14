import { useQuery } from '@tanstack/react-query'
import { api } from './client'
import type { MetaInfo } from './types'

/** Public server facts (demo mode, registration). Failure is surfaced as an error, never defaulted to mock values. */
export function useMeta() {
  return useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaInfo>('/meta'), staleTime: 5 * 60_000, retry: 1 })
}
