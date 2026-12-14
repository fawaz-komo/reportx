import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, ApiError, getToken, onUnauthorized, setToken } from '../api/client'
import { isMfaChallenge, type MfaChallenge, type SignInResult, type TokenResponse, type User } from '../api/types'

type Status = 'loading' | 'authed' | 'anon' | 'error'

interface AuthValue {
  user: User | null
  status: Status
  error: ApiError | null
  sessionExpired: boolean
  /** Resolves to a challenge when the account needs a second factor, otherwise signs in and resolves to null. */
  login: (email: string, password: string) => Promise<MfaChallenge | null>
  /** Finishes a two-factor sign-in with an authenticator or recovery code. */
  verifyMfa: (mfaToken: string, code: string) => Promise<void>
  register: (input: { email: string; password: string; display_name: string; organization?: string }) => Promise<void>
  logout: () => Promise<void>
  setUser: (u: User) => void
  adoptToken: (t: TokenResponse) => void
  retry: () => void
}

const Ctx = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const [user, setUser] = useState<User | null>(null)
  const [status, setStatus] = useState<Status>(getToken() ? 'loading' : 'anon')
  const [error, setError] = useState<ApiError | null>(null)
  const [sessionExpired, setSessionExpired] = useState(false)
  const [attempt, setAttempt] = useState(0)

  const clear = useCallback((expired = false) => {
    setToken(null)
    setUser(null)
    setStatus('anon')
    setSessionExpired(expired)
    qc.clear()
  }, [qc])

  useEffect(() => { onUnauthorized(() => clear(true)); return () => onUnauthorized(null) }, [clear])

  useEffect(() => {
    if (!getToken()) return
    let cancelled = false
    setStatus('loading')
    api.get<User>('/auth/me')
      .then(u => { if (!cancelled) { setUser(u); setStatus('authed'); setError(null) } })
      .catch((e: unknown) => {
        if (cancelled) return
        if (e instanceof ApiError && e.status === 401) return // handled by onUnauthorized
        setError(e instanceof ApiError ? e : new ApiError(0, 'unknown', 'Unexpected error.'))
        setStatus('error')
      })
    return () => { cancelled = true }
  }, [attempt])

  const adoptToken = useCallback((t: TokenResponse) => {
    setToken(t.access_token)
    setUser(t.user)
    setStatus('authed')
    setSessionExpired(false)
    setError(null)
  }, [])

  const value = useMemo<AuthValue>(() => ({
    user, status, error, sessionExpired,
    login: async (email, password) => {
      qc.clear()
      const r = await api.post<SignInResult>('/auth/login', { email, password }, false)
      if (isMfaChallenge(r)) return r
      adoptToken(r)
      return null
    },
    verifyMfa: async (mfaToken, code) => { adoptToken(await api.post<TokenResponse>('/auth/mfa/verify', { mfa_token: mfaToken, code }, false)) },
    register: async input => { qc.clear(); adoptToken(await api.post<TokenResponse>('/auth/register', input, false)) },
    logout: async () => {
      try { await api.post('/auth/logout') } catch { /* the server may be unreachable; sign out locally regardless */ }
      clear(false)
    },
    setUser, adoptToken,
    retry: () => setAttempt(a => a + 1),
  }), [user, status, error, sessionExpired, qc, adoptToken, clear])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth(): AuthValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth must be used inside AuthProvider')
  return v
}
