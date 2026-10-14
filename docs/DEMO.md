# Public demo

A hosted demo lets visitors explore ReportX without installing anything. It is a **read-only, synthetic-data** deployment.

## What visitors get
- A "Try the demo" button on the sign-in page (no password is shown or needed).
- One shared demo account holding one invented assessment, flagged `[DEMO]`.
- A banner on every page saying it is a demo.

## What the server enforces
Demo mode (`DEMO_MODE=true`) is enforced by the API, not by hiding buttons:
- Every non-GET request is refused with `403 demo_read_only`, except login, demo-login and logout.
- Registration is forced closed, whatever `ALLOW_REGISTRATION` says.
- Signing out of the shared account does not revoke other visitors' sessions.
- `POST /api/v1/auth/demo-login` returns `404` when demo mode is off.
- Normal ownership checks still apply, and `GET /api/v1/meta` reports whether demo mode is on.

## Deploying
1. Backend on Render using `deploy/render-demo.yaml` (managed PostgreSQL, a persistent disk for the seeded evidence files, seed run before each deploy). Set `CORS_ORIGINS` to the frontend URL.
2. Frontend on Vercel: root directory `frontend`, env var `VITE_API_URL=https://<your-render-service>.onrender.com/api/v1`.
3. Landing page: set `VITE_APP_URL` (Vercel) and `SITE_APP_URL` (GitHub repository variable) to the frontend URL to enable the "Open the app" button.
4. Check `GET <api>/health` and `GET <api>/api/v1/meta` (should show `"demo_mode": true`).

## Honest limits
- The deploy files were written and linted here but not run against Render or Vercel; expect to adjust on first deploy.
- The demo is not a security-audited service. Never put real data in it.
- The shared account means every visitor sees the same data (it is read-only, so they cannot alter it).
- The rate limiter is per process; the demo is not hardened against abuse.
- Free tiers may sleep, so the first request can be slow.
