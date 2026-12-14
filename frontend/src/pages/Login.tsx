import { Brand } from '../components/Logo'
import { useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { ApiError } from '../api/client'
import { fieldErrorLookup } from '../lib/forms'
import { useMeta } from '../api/meta'
import { oauthErrorMessage, oauthStartUrl, PROVIDER_LABELS } from '../lib/oauth'
import type { MfaChallenge, TokenResponse } from '../api/types'
import { MfaPrompt } from '../components/MfaPrompt'
import { api } from '../api/client'
import { Button, FormError, TextField } from '../components/ui'

export default function Login() {
  const { status, login, register, sessionExpired, adoptToken } = useAuth()
  const meta = useMeta()
  const demo = meta.data?.demo_mode === true
  const providers = meta.data?.oauth_providers ?? []
  const [oauthError] = useState(() => {
    const code = new URLSearchParams(window.location.hash.slice(1)).get('oauth_error')
    if (code) window.history.replaceState(null, '', window.location.pathname)
    return oauthErrorMessage(code)
  })
  const registrationOpen = meta.data?.registration_open !== false
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [f, setF] = useState({ email: '', password: '', display_name: '', organization: '' })
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [challenge, setChallenge] = useState<MfaChallenge | null>(null)
  if (status === 'authed') return <Navigate to="/" replace />
  if (challenge) return (
    <div className="auth-page">
      <main className="auth-card">
        <div className="brand"><Brand /></div>
        <h1>Two-factor authentication</h1>
        <MfaPrompt challenge={challenge} onCancel={() => { setChallenge(null); setF(s => ({ ...s, password: '' })) }} />
      </main>
    </div>
  )
  const err = fieldErrorLookup(error)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(s => ({ ...s, [k]: e.target.value }))
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (pending) return
    setPending(true); setError(null)
    try {
      if (mode === 'login') setChallenge(await login(f.email, f.password))
      else await register({ email: f.email, password: f.password, display_name: f.display_name, organization: f.organization || undefined })
    } catch (x) { setError(x instanceof ApiError ? x : new ApiError(0, 'unknown', 'Unexpected error.')) }
    finally { setPending(false) }
  }
  const tryDemo = async () => {
    if (pending) return
    setPending(true); setError(null)
    try { adoptToken(await api.post<TokenResponse>('/auth/demo-login', {}, false)) }
    catch (x) { setError(x instanceof ApiError ? x : new ApiError(0, 'unknown', 'Unexpected error.')) }
    finally { setPending(false) }
  }
  return (
    <div className="auth-page">
      <main className="auth-card">
        <div className="brand"><Brand /></div>
        <h1>{mode === 'login' ? 'Sign in' : 'Create your account'}</h1>
        <p className="auth-tagline">From raw evidence to actionable intelligence.</p>
        {sessionExpired && mode === 'login' && <div className="form-error" role="alert"><strong>Your session expired. Please sign in again.</strong></div>}
        {demo && (
          <div className="banner-readonly" role="status">
            <strong>Public demo.</strong> Synthetic sample data only, and the server blocks all edits.
            <div style={{ marginTop: 10 }}><Button type="button" variant="primary" block loading={pending} onClick={() => void tryDemo()}>Try the demo</Button></div>
          </div>
        )}
        {oauthError && <div className="form-error" role="alert"><strong>{oauthError}</strong></div>}
        {providers.length > 0 && (
          <>
            <div className="oauth-buttons">
              {providers.map(p => (
                <a key={p} className="btn secondary block" href={oauthStartUrl(p)}>Continue with {PROVIDER_LABELS[p]}</a>
              ))}
            </div>
            <div className="oauth-divider" role="separator"><span>or use email</span></div>
          </>
        )}
        <form onSubmit={submit}>
          {mode === 'register' && <TextField label="Your name" required autoComplete="name" value={f.display_name} onChange={set('display_name')} error={err('display_name')} />}
          <TextField label="Email" type="email" required autoComplete="email" value={f.email} onChange={set('email')} error={err('email')} data-autofocus autoFocus />
          <TextField label="Password" type="password" required autoComplete={mode === 'login' ? 'current-password' : 'new-password'} minLength={mode === 'register' ? 12 : undefined}
            value={f.password} onChange={set('password')} error={err('password')} hint={mode === 'register' ? 'At least 12 characters. A long passphrase works well.' : undefined} />
          {mode === 'register' && <TextField label="Organization (optional)" autoComplete="organization" value={f.organization} onChange={set('organization')} error={err('organization')} />}
          <FormError error={error} />
          <Button type="submit" variant="primary" block loading={pending}>{mode === 'login' ? 'Sign in' : 'Create account'}</Button>
        </form>
        {registrationOpen && <button className="text-link auth-switch" onClick={() => { setMode(m => m === 'login' ? 'register' : 'login'); setError(null) }}>
          {mode === 'login' ? 'New to ReportX? Create an account' : 'Already have an account? Sign in'}
        </button>}
      </main>
    </div>
  )
}
