import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useGet } from '../api/hooks'
import type { Assessment, Page } from '../api/types'
import type { ApiError } from '../api/client'

const KEY = 'reportx.activeAssessment'

interface Value {
  assessments: Assessment[]
  active: Assessment | null
  activeId: string | null
  loading: boolean
  error: ApiError | null
  readOnly: boolean
  select: (id: string | null) => void
  refetch: () => void
}
const Ctx = createContext<Value | null>(null)

const readStored = (): string | null => { try { return localStorage.getItem(KEY) } catch { return null } }

/**
 * The assessment the person is currently working in. Only a per-viewer convenience is stored
 * locally (which assessment is selected); every record itself lives on the server.
 */
export function ActiveAssessmentProvider({ children }: { children: ReactNode }) {
  const q = useGet<Page<Assessment>>('/assessments', { page_size: 100, archived: 'include', sort: 'updated_at', order: 'desc' })
  const [storedId, setStoredId] = useState<string | null>(readStored)
  const { refetch } = q
  const assessments = useMemo(() => q.data?.items ?? [], [q.data])

  const active = useMemo(() => {
    if (!assessments.length) return null
    return assessments.find(a => a.id === storedId) ?? assessments.find(a => !a.is_archived) ?? assessments[0]
  }, [assessments, storedId])

  useEffect(() => {
    if (active && active.id !== storedId) setStoredId(active.id)
  }, [active, storedId])

  const select = useCallback((id: string | null) => {
    setStoredId(id)
    try { if (id) localStorage.setItem(KEY, id); else localStorage.removeItem(KEY) } catch { /* ignore */ }
  }, [])

  const value = useMemo<Value>(() => ({
    assessments, active, activeId: active?.id ?? null, loading: q.isLoading, error: q.error,
    readOnly: !!active?.is_archived, select, refetch: () => { void refetch() },
  }), [assessments, active, q.isLoading, q.error, refetch, select])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useActiveAssessment(): Value {
  const v = useContext(Ctx)
  if (!v) throw new Error('useActiveAssessment must be used inside ActiveAssessmentProvider')
  return v
}
