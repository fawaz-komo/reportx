import { useEffect, useRef, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { api, ApiError } from '../api/client'
import { isMfaChallenge, type MfaChallenge, type SignInResult } from '../api/types'
import { Brand } from '../components/Logo'
import { MfaPrompt } from '../components/MfaPrompt'
import { useAuth } from '../auth/AuthContext'
import { Spinner, ErrorState } from '../components/ui'

/** Lands here after a provider sign-in with a single-use code in the URL fragment. */
export default function AuthCallback() {
  const { adoptToken, status } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState<unknown>(null)
  const [challenge, setChallenge] = useState<MfaChallenge | null>(null)
  const started = useRef(false)

  useEffect(() => {
    if (started.current) return // React StrictMode runs effects twice; the code can only be used once
    started.current = true
    const code = new URLSearchParams(window.location.hash.slice(1)).get('code')
    // Remove the code from the address bar and history straight away.
    window.history.replaceState(null, '', window.location.pathname)
    if (!code) { navigate('/login', { replace: true }); return }
    api.post<SignInResult>('/auth/oauth/exchange', { code }, false)
      .then(r => {
        if (isMfaChallenge(r)) { setChallenge(r); return }
        adoptToken(r); navigate('/', { replace: true })
      })
      .catch((e: unknown) => setError(e instanceof ApiError ? e : new ApiError(0, 'unknown', 'Unexpected error.')))
  }, [adoptToken, navigate])

  if (status === 'authed') return <Navigate to="/" replace />
  if (challenge) return (
    <div className="auth-page">
      <main className="auth-card">
        <div className="brand"><Brand /></div>
        <h1>Two-factor authentication</h1>
        <MfaPrompt challenge={challenge} onCancel={() => navigate('/login', { replace: true })} />
      </main>
    </div>
  )
  if (error) return <div className="boot"><ErrorState error={error} title="Could not complete sign-in" onRetry={() => navigate('/login', { replace: true })} /></div>
  return <div className="boot"><Spinner label="Signing you in" /></div>
}
