import { useState } from 'react'
import { api, API_URL } from '../api/client'
import { useMutate } from '../api/hooks'
import type { TokenResponse, User } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { setPreference, useThemePreference } from '../lib/theme'
import { useToast } from '../components/toast'
import { Button, Card, FormError, PageHeading, SelectField, TextField } from '../components/ui'
import { fieldErrorLookup } from '../lib/forms'
import { TwoFactorCard } from '../components/TwoFactor'

export default function Settings() {
  const { user, setUser, adoptToken, logout } = useAuth()
  const themePref = useThemePreference()
  const toast = useToast()
  const [profile, setProfile] = useState({ display_name: user?.display_name ?? '', organization: user?.organization ?? '' })
  const [prefs, setPrefs] = useState({ page_size: String(user?.preferences.page_size ?? 25), report_author: user?.preferences.report_author ?? '' })
  const [pw, setPw] = useState({ current_password: '', new_password: '' })
  const saveProfile = useMutate((body: Record<string, unknown>) => api.patch<User>('/auth/me', body))
  const savePrefs = useMutate((body: Record<string, unknown>) => api.patch<User>('/auth/me', body))
  // The old token is revoked by the change: adopt the new one before useMutate refetches every query.
  const changePw = useMutate(async (body: Record<string, unknown>) => {
    const t = await api.post<TokenResponse>('/auth/change-password', body)
    adoptToken(t)
    return t
  })
  const pe = fieldErrorLookup(saveProfile.error), pr = fieldErrorLookup(savePrefs.error), pwe = fieldErrorLookup(changePw.error)
  return (
    <section className="page-section narrow">
      <PageHeading eyebrow="ACCOUNT" title="Settings" description="Profile and preferences stored on the server for your account." />
      <Card title="Profile">
        <form onSubmit={e => { e.preventDefault(); saveProfile.mutate({ display_name: profile.display_name, organization: profile.organization || null }, { onSuccess: u => { setUser(u); toast('Profile saved.') } }) }}>
          <TextField label="Display name" required value={profile.display_name} onChange={e => setProfile(p => ({ ...p, display_name: e.target.value }))} error={pe('display_name')} />
          <TextField label="Organization" value={profile.organization} onChange={e => setProfile(p => ({ ...p, organization: e.target.value }))} error={pe('organization')} />
          <TextField label="Email" value={user?.email ?? ''} disabled hint="The email address cannot be changed." readOnly />
          <FormError error={saveProfile.error} />
          <Button type="submit" variant="primary" loading={saveProfile.isPending}>Save profile</Button>
        </form>
      </Card>
      <Card title="Preferences" subtitle="Used across the application">
        <form onSubmit={e => { e.preventDefault(); savePrefs.mutate({ preferences: { page_size: Number(prefs.page_size), report_author: prefs.report_author } }, { onSuccess: u => { setUser(u); toast('Preferences saved.') } }) }}>
          <SelectField label="Rows per page" value={prefs.page_size} onChange={e => setPrefs(p => ({ ...p, page_size: e.target.value }))} options={['10', '25', '50', '100'].map(v => ({ value: v, label: v }))} error={pr('preferences.page_size')} hint="Applies to findings, assets, evidence, notes and reports lists." />
          <TextField label="Default report author" value={prefs.report_author} onChange={e => setPrefs(p => ({ ...p, report_author: e.target.value }))} maxLength={120} error={pr('preferences.report_author')} hint="Pre-fills the author of new reports. Falls back to your display name." />
          <FormError error={savePrefs.error} />
          <Button type="submit" variant="primary" loading={savePrefs.isPending}>Save preferences</Button>
        </form>
      </Card>
      <Card title="Appearance" subtitle="Saved in this browser only.">
        <div className="theme-options" role="radiogroup" aria-label="Theme">
          {([['system', 'Match my device'], ['light', 'Light'], ['dark', 'Dark']] as const).map(([value, label]) => (
            <label key={value}><input type="radio" name="theme" value={value} checked={themePref === value} onChange={() => setPreference(value)} /><span>{label}</span></label>
          ))}
        </div>
      </Card>
      <Card title="Password and sessions">
        {user?.has_password ? <form onSubmit={e => { e.preventDefault(); changePw.mutate(pw, { onSuccess: () => { setPw({ current_password: '', new_password: '' }); toast('Password changed. Other sessions were signed out.') } }) }}>
          <TextField label="Current password" type="password" autoComplete="current-password" required value={pw.current_password} onChange={e => setPw(p => ({ ...p, current_password: e.target.value }))} error={pwe('current_password')} />
          <TextField label="New password" type="password" autoComplete="new-password" required minLength={12} value={pw.new_password} onChange={e => setPw(p => ({ ...p, new_password: e.target.value }))} error={pwe('new_password')} hint="At least 12 characters." />
          <FormError error={changePw.error} />
          <Button type="submit" variant="primary" loading={changePw.isPending}>Change password</Button>
        </form> : <p className="muted-text">This account signs in with an external provider (Google, GitHub or Apple), so it has no ReportX password.</p>}
        <hr className="rule" />
        <p className="muted-text">Signing out ends your session on every device.</p>
        <Button onClick={() => void logout()}>Sign out everywhere</Button>
      </Card>
      <TwoFactorCard />
      <Card title="About this server">
        <dl className="kv-list"><dt>API endpoint</dt><dd className="mono wrap">{API_URL}</dd><dt>AI features</dt><dd>Not implemented. Nothing is sent to an AI provider.</dd></dl>
      </Card>
    </section>
  )
}
