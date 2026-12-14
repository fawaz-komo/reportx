import { useState, type FormEvent } from 'react'
import { api } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type { MfaSetup, MfaStatus, TokenResponse, User } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { fieldErrorLookup } from '../lib/forms'
import { formatDate } from '../lib/format'
import { useToast } from './toast'
import { Button, Card, ErrorState, FormError, Spinner, TextField } from './ui'

type Step = { kind: 'idle' } | { kind: 'scan'; setup: MfaSetup } | { kind: 'codes'; codes: string[]; fresh: boolean }

/** Settings card: turn two-factor authentication on or off and manage recovery codes. */
export function TwoFactorCard() {
  const { user, adoptToken, setUser } = useAuth()
  const toast = useToast()
  const status = useGet<MfaStatus>('/auth/mfa')
  const [step, setStep] = useState<Step>({ kind: 'idle' })
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [action, setAction] = useState<'none' | 'disable' | 'regenerate'>('none')

  const setup = useMutate((body: { password?: string }) => api.post<MfaSetup>('/auth/mfa/setup', body))
  // Turning it on signs out every other session, including the token this page holds. Adopt the new token
  // inside the mutation, before useMutate refetches every query, or the refetch would use the revoked one.
  const enable = useMutate(async (body: { code: string }) => {
    const r = await api.post<{ recovery_codes: string[]; token: TokenResponse }>('/auth/mfa/enable', body)
    adoptToken(r.token)
    return r
  })
  const disable = useMutate((body: { code: string; password?: string }) => api.post<User>('/auth/mfa/disable', body))
  const regenerate = useMutate((body: { code: string }) => api.post<{ recovery_codes: string[] }>('/auth/mfa/recovery-codes', body))

  const hasPassword = user?.has_password ?? false
  const reset = () => { setPassword(''); setCode(''); setAction('none'); setup.reset(); enable.reset(); disable.reset(); regenerate.reset() }
  const pw = hasPassword ? { password } : {}

  if (step.kind === 'codes') return (
    <Card title="Two-factor authentication" subtitle={step.fresh ? 'Two-factor authentication is on.' : 'New recovery codes created. The old ones no longer work.'}>
      <RecoveryCodes codes={step.codes} email={user?.email ?? ''} />
      <Button variant="primary" onClick={() => { setStep({ kind: 'idle' }); reset() }}>I have saved these codes</Button>
    </Card>
  )

  if (step.kind === 'scan') {
    const ce = fieldErrorLookup(enable.error)
    const submit = (e: FormEvent) => {
      e.preventDefault()
      enable.mutate({ code }, {
        onSuccess: r => { setStep({ kind: 'codes', codes: r.recovery_codes, fresh: true }); toast('Two-factor authentication is on. Other sessions were signed out.') },
        onError: () => setCode(''),
      })
    }
    return (
      <Card title="Two-factor authentication" subtitle="Step 2 of 2: connect your authenticator app">
        <ol className="mfa-steps">
          <li>Scan this QR code with an authenticator app (for example 1Password, Bitwarden, Google Authenticator or Microsoft Authenticator).</li>
          <li>Enter the 6-digit code the app shows to finish.</li>
        </ol>
        <div className="mfa-setup">
          <img className="mfa-qr" alt="QR code to add ReportX to an authenticator app" src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(step.setup.qr_svg)}`} width={180} height={180} />
          <div>
            <p className="muted-text">Can't scan it? Enter this key in the app instead:</p>
            <code className="mfa-secret" aria-label="Setup key">{step.setup.secret.match(/.{1,4}/g)?.join(' ')}</code>
          </div>
        </div>
        <form onSubmit={submit}>
          <TextField label="Authentication code" required autoFocus autoComplete="one-time-code" inputMode="numeric" pattern="[0-9 ]{6,7}" maxLength={7}
            value={code} onChange={e => setCode(e.target.value)} error={ce('code')} />
          {!ce('code') && <FormError error={enable.error} />}
          <div className="row-actions">
            <Button type="submit" variant="primary" loading={enable.isPending}>Turn on</Button>
            <Button onClick={() => { setStep({ kind: 'idle' }); reset() }}>Cancel</Button>
          </div>
        </form>
      </Card>
    )
  }

  if (status.isPending) return <Card title="Two-factor authentication"><Spinner /></Card>
  if (status.error) return <Card title="Two-factor authentication"><ErrorState error={status.error} onRetry={() => void status.refetch()} /></Card>
  const s = status.data

  if (!s.enabled) {
    const se = fieldErrorLookup(setup.error)
    const start = (e: FormEvent) => {
      e.preventDefault()
      setup.mutate(pw, { onSuccess: r => { setPassword(''); setStep({ kind: 'scan', setup: r }) } })
    }
    return (
      <Card title="Two-factor authentication" subtitle="Off">
        <p className="muted-text">
          Ask for a code from an authenticator app every time you sign in{hasPassword ? '' : ' with your provider'}, so a stolen {hasPassword ? 'password' : 'provider account'} is not enough to get in.
        </p>
        <form onSubmit={start}>
          {hasPassword && <TextField label="Current password" type="password" autoComplete="current-password" required value={password}
            onChange={e => setPassword(e.target.value)} error={se('password')} hint="Confirm it's you before changing sign-in security." />}
          {!se('password') && <FormError error={setup.error} />}
          <Button type="submit" variant="primary" loading={setup.isPending}>Set up two-factor authentication</Button>
        </form>
      </Card>
    )
  }

  const busy = action === 'disable' ? disable : regenerate
  const ae = fieldErrorLookup(busy.error)
  const submitAction = (e: FormEvent) => {
    e.preventDefault()
    if (action === 'disable') {
      disable.mutate({ code, ...pw }, {
        onSuccess: u => { setUser(u); reset(); toast('Two-factor authentication is off.') },
        onError: () => setCode(''),
      })
    } else {
      regenerate.mutate({ code }, {
        onSuccess: r => { reset(); setStep({ kind: 'codes', codes: r.recovery_codes, fresh: false }) },
        onError: () => setCode(''),
      })
    }
  }
  return (
    <Card title="Two-factor authentication" subtitle={`On since ${formatDate(s.enabled_at)}`}>
      <dl className="kv-list">
        <dt>Recovery codes left</dt>
        <dd>{s.recovery_codes_left} of 10{s.recovery_codes_left <= 3 && <span className="muted-text"> (consider creating new ones)</span>}</dd>
      </dl>
      {action === 'none' ? (
        <div className="row-actions">
          <Button onClick={() => setAction('regenerate')}>Create new recovery codes</Button>
          <Button variant="danger" onClick={() => setAction('disable')}>Turn off</Button>
        </div>
      ) : (
        <form onSubmit={submitAction}>
          <p className="muted-text">
            {action === 'disable'
              ? 'Turning this off means only your password is needed to sign in.'
              : 'This replaces all your recovery codes. The old ones stop working.'}
          </p>
          {action === 'disable' && hasPassword && <TextField label="Current password" type="password" autoComplete="current-password" required
            value={password} onChange={e => setPassword(e.target.value)} error={ae('password')} />}
          <TextField label="Authentication code or recovery code" required autoFocus autoComplete="one-time-code" maxLength={32} spellCheck={false}
            value={code} onChange={e => setCode(e.target.value)} error={ae('code')} />
          {!ae('code') && !ae('password') && <FormError error={busy.error} />}
          <div className="row-actions">
            <Button type="submit" variant={action === 'disable' ? 'danger' : 'primary'} loading={busy.isPending}>
              {action === 'disable' ? 'Turn off two-factor authentication' : 'Create new codes'}
            </Button>
            <Button onClick={reset}>Cancel</Button>
          </div>
        </form>
      )}
    </Card>
  )
}

function RecoveryCodes({ codes, email }: { codes: string[]; email: string }) {
  const toast = useToast()
  const text = `ReportX recovery codes for ${email}\nEach code can be used once to sign in without your authenticator app.\n\n${codes.join('\n')}\n`
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); toast('Recovery codes copied.') }
    catch { toast('Could not copy. Select the codes and copy them by hand.', 'error') }
  }
  const download = () => {
    const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
    const a = document.createElement('a')
    a.href = url; a.download = 'reportx-recovery-codes.txt'; a.click()
    URL.revokeObjectURL(url)
  }
  return (
    <>
      <p className="muted-text">
        Save these recovery codes somewhere safe, such as a password manager. If you lose your phone, each code lets you sign in once.
        <strong> They are shown only now.</strong>
      </p>
      <ul className="mfa-codes" aria-label="Recovery codes">{codes.map(c => <li key={c}><code>{c}</code></li>)}</ul>
      <div className="row-actions mfa-code-actions">
        <Button onClick={() => void copy()}>Copy</Button>
        <Button onClick={download}>Download .txt</Button>
      </div>
    </>
  )
}
