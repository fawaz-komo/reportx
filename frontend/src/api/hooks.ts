import { keepPreviousData, QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError, type Params } from './client'

export function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        refetchOnWindowFocus: true,
        // Client errors (4xx) are not retried. A dropped connection is retried once.
        retry: (count, err) => (err instanceof ApiError ? err.status === 0 && count < 1 : count < 1),
      },
      mutations: { retry: false },
    },
  })
}
/** GET with caching. Pass `path = null` to disable. */
export function useGet<T>(path: string | null, params?: Params, opts: { enabled?: boolean; keepPrevious?: boolean } = {}) {
  return useQuery<T, ApiError>({
    queryKey: ['api', path, params ?? {}],
    queryFn: () => api.get<T>(path as string, params),
    enabled: path !== null && opts.enabled !== false,
    placeholderData: opts.keepPrevious ? keepPreviousData : undefined,
  })
}

/**
 * Mutation that invalidates every cached API query on success, so lists, detail pages, the dashboard
 * and the knowledge graph all reflect the change straight away.
 */
export function useMutate<TVars, TRes = unknown>(fn: (vars: TVars) => Promise<TRes>) {
  const qc = useQueryClient()
  return useMutation<TRes, ApiError, TVars>({
    mutationFn: fn,
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['api'] }) },
  })
}
