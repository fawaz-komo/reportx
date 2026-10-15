import { API_URL } from '../api/client'
import type { OAuthProvider } from '../api/types'

export const PROVIDER_LABELS: Record<OAuthProvider, string> = { google: 'Google', github: 'GitHub', apple: 'Apple' }

/** Provider sign-in is a full-page redirect through the API, which sends the browser back to /auth/callback. */
export const oauthStartUrl = (p: OAuthProvider) => `${API_URL}/auth/oauth/${p}/start`

const ERRORS: Record<string, string> = {
  access_denied: 'Sign-in was cancelled.',
  email_in_use: 'An account with this email already exists. Sign in with your email and password instead.',
  email_unverified: 'The provider did not give us a verified email address, so we could not sign you in.',
  registration_closed: 'New accounts are not being accepted on this server.',
  account_disabled: 'This account is disabled.',
  state_missing: 'The sign-in session was lost (cookies may be blocked). Please try again.',
  state_expired: 'The sign-in took too long. Please try again.',
  state_mismatch: 'The sign-in could not be verified. Please try again.',
  provider_unreachable: 'The provider could not be reached. Please try again.',
}
export const oauthErrorMessage = (code: string | null): string | null =>
  code ? (ERRORS[code] ?? 'Sign-in with the provider failed. Please try again.') : null
