# Sign in with Google, GitHub and Apple (optional)

Email and password sign-in always works, including for self-hosted Docker installs. Provider sign-in is an
**extra**: each provider is offered on the sign-in page only when you configure it. With nothing configured,
nothing changes.

## How it works
1. The sign-in page links to `GET /api/v1/auth/oauth/{provider}/start`, which redirects to the provider
   (authorization-code flow with PKCE and a random `state`, kept in a short-lived signed HttpOnly cookie).
2. The provider redirects back to `/api/v1/auth/oauth/{provider}/callback` (Apple uses a form POST).
3. The server exchanges the code, reads the provider's user id and **verified** email, and creates or finds the account.
4. The browser is sent to `FRONTEND_URL/auth/callback#code=…` with a single-use code (valid 60 seconds, stored hashed).
   The web app swaps it for a normal ReportX session token. Tokens never appear in URLs and provider tokens are not stored.

## Account rules (deliberate)
- An account is identified by the provider's user id, not the email, so changing your email at the provider is safe.
- **An email that already belongs to an email-and-password account is not linked automatically.** Registration
  does not verify email addresses, so auto-linking would let someone register a victim's address first and later
  share the account. That person is told to sign in with their password. Linking from Settings is not built yet.
- Provider-only accounts have no ReportX password (Settings says so).
- New provider accounts follow `ALLOW_REGISTRATION`; with registration closed only existing provider accounts can sign in.
- Never offered in demo mode.
- If the account has two-factor authentication on, the exchange returns a two-factor challenge instead of a
  session token, the same as password sign-in (see [TWO-FACTOR.md](TWO-FACTOR.md)).

## Settings
| Variable | Meaning |
|---|---|
| `PUBLIC_API_URL` | Public origin of this API, used to build callback URLs (https in production) |
| `FRONTEND_URL` | Origin of the web app (where the browser returns after sign-in) |
| `OAUTH_GOOGLE_CLIENT_ID` / `_SECRET` | Google OAuth client |
| `OAUTH_GITHUB_CLIENT_ID` / `_SECRET` | GitHub OAuth app |
| `OAUTH_APPLE_CLIENT_ID` / `_TEAM_ID` / `_KEY_ID` / `_PRIVATE_KEY` | Apple Services ID, team id, key id and `.p8` key contents |

The API refuses to start if a provider is configured without valid `PUBLIC_API_URL` / `FRONTEND_URL`.

## Registering the app with each provider
Redirect (callback) URL to register is `PUBLIC_API_URL + /api/v1/auth/oauth/<provider>/callback`.

- **Google:** Google Cloud Console → APIs & Services → Credentials → Create OAuth client ID → Web application. Add the
  callback URL as an authorized redirect URI. You will also need to configure the consent screen.
- **GitHub:** Settings → Developer settings → OAuth Apps → New OAuth App. GitHub allows one callback URL per app,
  so use a separate app for local development and for production.
- **Apple:** needs a paid Apple Developer Program membership. Create an App ID with Sign in with Apple, a Services ID
  (its identifier is `OAUTH_APPLE_CLIENT_ID`), register your domain and the return URL, and create a Sign in with Apple
  key (`.p8`, whose Key ID is `OAUTH_APPLE_KEY_ID`). Apple requires an https return URL on a real domain, so it cannot
  be tried on `localhost`. Apple sends the user's name only on the first authorization.

Provider consoles change; follow their current documentation if a step differs.

## What has and has not been verified
- Tested with mocked provider endpoints (no network): the whole flow for all three providers, state and cookie
  handling, PKCE, unverified emails, single-use and expired codes, account rules, closed registration, and start-up validation.
- Tested in a real Chromium browser against a local **fake** Google (`e2e/oauth_dev_stack.py`), which exercises the
  redirects, cookie and the web app's callback page.
- **Not tested against real Google, GitHub or Apple.** Apple in particular (client-secret JWT, `form_post`,
  `id_token` verification) follows Apple's documented behaviour but has only been exercised against a stand-in. Test each
  provider with your own credentials before relying on it.
- Not an audit. Rate limiting is per process, and there is no account linking, unlinking or "sign out of provider" flow.
