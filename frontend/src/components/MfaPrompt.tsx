import { useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import type { MfaChallenge } from '../api/types'
import { fieldErrorLookup } from '../lib/forms'
import { Button, FormError, TextField } from './ui'

/** Second sign-in step: asks for an authenticator code, or a recovery code instead. */
export function MfaPrompt({ challenge, onCancel }: { challenge: MfaChallenge; onCancel: () => void }) {
  const { verifyMfa } = useAuth()
  const [recovery, setRecovery] = useState(false)
  const [code, setCode] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const err = fieldErrorLookup(error)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (pending) return
    setPending(true); setError(null)
    try { await verifyMfa(challenge.mfa_token, code) }
    catch (x) { setError(x instanceof ApiError ? x : new ApiError(0, 'unknown', 'Unexpected error.')); setCode('') }
    finally { setPending(false) }
  }
  // An expired challenge cannot be retried with another code: the user has to start again.
  const expired = error instanceof ApiError && error.status === 401
  return (
    <form onSubmit={submit}>
      <p className="muted-text">
        {recovery
          ? 'Enter one of the recovery codes you saved when you turned on two-factor authentication. Each code works once.'
          : 'Open your authenticator app and enter the 6-digit code for ReportX.'}
      </p>
      <TextField
        key={recovery ? 'recovery' : 'totp'}
        label={recovery ? 'Recovery code' : 'Authentication code'}
        required autoFocus data-autofocus
        autoComplete="one-time-code"
        inputMode={recovery ? 'text' : 'numeric'}
        pattern={recovery ? undefined : '[0-9 ]{6,7}'}
        maxLength={recovery ? 32 : 7}
        spellCheck={false}
        value={code}
        onChange={e => setCode(e.target.value)}
        error={err('code')}
      />
      {!err('code') && <FormError error={error} />}
      {expired
        ? <Button type="button" variant="primary" block onClick={onCancel}>Sign in again</Button>
        : <Button type="submit" variant="primary" block loading={pending}>Verify</Button>}
      <div className="mfa-prompt-links">
        <button type="button" className="text-link" onClick={() => { setRecovery(r => !r); setCode(''); setError(null) }}>
          {recovery ? 'Use my authenticator app' : 'Use a recovery code'}
        </button>
        <button type="button" className="text-link" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}
