# Two-factor authentication

Each user can turn on two-factor authentication in **Settings → Two-factor authentication**. After that, signing
in needs a 6-digit code from an authenticator app as well as the password (or the Google, GitHub or Apple sign-in).
It is optional per user. An administrator cannot require it yet.

## For users
1. Enter your password and choose **Set up two-factor authentication** (accounts that sign in only through a
   provider have no password, so they skip this step).
2. Scan the QR code with an authenticator app such as 1Password, Bitwarden, Google Authenticator or Microsoft
   Authenticator, or type in the key shown under it.
3. Enter the code the app shows. Two-factor is now on, and every other session is signed out.
4. Save the 10 **recovery codes** shown. Each works once, in place of an app code. They are shown only once;
   **Create new recovery codes** in Settings replaces them all.

To turn it off you need your password and a current code or a recovery code.

## How it works
- Codes are standard TOTP (RFC 6238: HMAC-SHA1, 6 digits, 30 seconds). One step of clock drift either way is
  accepted, and a code cannot be used twice: the server records the last accepted step with a conditional update.
- `POST /auth/login` (and the provider exchange `POST /auth/oauth/exchange`) answer
  `{"mfa_required": true, "mfa_token": "…", "expires_at": "…"}` instead of a session token. The `mfa_token` lasts
  5 minutes, is not accepted as an access token, and stops working when the user signs out everywhere.
  `POST /auth/mfa/verify` with `{"mfa_token", "code"}` returns the normal session token.
- Code attempts are limited per account by `MFA_RATE_LIMIT` (default 5 per 5 minutes) on top of the sign-in limits.
  Like the other limits this is per process.
- TOTP secrets are encrypted in the database with a key derived from `SECRET_KEY`. Recovery codes are stored as
  SHA-256 hashes and spent with a conditional update, so each works exactly once.

## Changing `SECRET_KEY`
Changing `SECRET_KEY` already signs everyone out. With two-factor on, it also makes the stored secrets
unreadable, so authenticator codes stop working for everyone who enabled it. Those users can still sign in with a
recovery code, turn two-factor off and set it up again. Users without recovery codes need an administrator to
clear their second factor in the database:

```sql
UPDATE users SET mfa_secret = NULL, mfa_pending_secret = NULL, mfa_enabled_at = NULL, mfa_last_step = NULL WHERE email = 'user@example.org';
DELETE FROM mfa_recovery_codes WHERE user_id = (SELECT id FROM users WHERE email = 'user@example.org');
```

## Settings
| Variable | Default | Meaning |
|---|---|---|
| `MFA_RATE_LIMIT` | `5/300` | Two-factor code attempts per account, `count/window-seconds` |
| `MFA_ISSUER` | `ReportX` | Name shown in authenticator apps next to the account |

## Not built yet
Requiring two-factor for every account, WebAuthn/passkeys, and remembering a trusted device.
