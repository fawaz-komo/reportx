# Deployment guide

ReportX has three independently deployable parts:

| Part | What it is | Where it can run |
|---|---|---|
| Landing page `site/` | Static files | GitHub Pages, Vercel, Netlify, any static host |
| Frontend `frontend/` | Static single-page app | Vercel, Netlify, Cloudflare Pages, nginx |
| Backend `backend/` | Python server (FastAPI) | Any host that runs Python servers: Render, Fly.io, Railway, a VPS, Docker |
| Database | PostgreSQL | A managed PostgreSQL service or your own server, hosted **separately** from the app |

**GitHub Pages serves static files only. It cannot run the backend or a database.** Use it, if at all, for `site/`.

> Not every path below has been exercised end to end. What was verified when this was written: backend tests on SQLite and PostgreSQL 16, migrations, frontend and landing-page builds, a browser smoke test of the app on SQLite, and the landing page served from a sub-path. **Not** verified: Docker Compose, the Render blueprint, the Vercel configuration, and the GitHub Actions workflows (written but never run). Test your own deployment with synthetic data first.

## Recommended topology
```
https://reportx.example.org      landing page (GitHub Pages or Vercel)
https://app.example.org          frontend (Vercel)         VITE_API_URL=https://api.example.org/api/v1
https://api.example.org          backend (Render/Fly/VPS)  CORS_ORIGINS=https://app.example.org
PostgreSQL (managed) + persistent disk for evidence files
```
Serving the frontend and API from one origin (as the Docker setup does with nginx) avoids CORS entirely.

## Environment variables

### Backend (`backend/.env.example`)
| Variable | Required in production | Notes |
|---|---|---|
| `ENVIRONMENT` | yes: `production` | Enables the strict startup checks |
| `DATABASE_URL` | yes | `postgresql+psycopg2://user:pass@host:5432/db` (add `?sslmode=require` if your provider needs it) |
| `SECRET_KEY` | yes, >= 32 chars | Signs access tokens and encrypts two-factor secrets. Rotating it signs everyone out and breaks authenticator codes until users re-enrol (see [TWO-FACTOR.md](TWO-FACTOR.md#changing-secret_key)) |
| `CORS_ORIGINS` | yes (cross-origin) | Comma-separated exact origins, e.g. `https://app.example.org`. `*` is rejected |
| `STORAGE_DIR` | yes | Must be on **persistent** storage and not publicly served |
| `MAX_UPLOAD_MB` | no (25) | Keep any proxy body limit at or above this |
| `ALLOW_REGISTRATION` | recommended `false` | Create your accounts first, then disable sign-up |
| `ACCESS_TOKEN_MINUTES` | no (60) | No refresh token: users sign in again afterwards |
| `LOGIN_RATE_LIMIT`, `REGISTER_RATE_LIMIT`, `UPLOAD_RATE_LIMIT` | no | `count/window-seconds`. Per process only |
| `LOGIN_ACCOUNT_RATE_LIMIT` | no (`30/900`) | Failed or successful sign-in attempts per account across all addresses; slows guessing spread over many IPs. Per process only |
| `MFA_RATE_LIMIT` | no (`5/300`) | Two-factor code attempts per account. Per process only |
| `MFA_ISSUER` | no (`ReportX`) | Name shown in authenticator apps |
| `TRUST_PROXY_HEADERS` | `true` behind your proxy | Only when a proxy you control appends to `X-Forwarded-For` |
| `TRUSTED_PROXY_HOPS` | no (`1`) | Number of proxies you run in front of the app. The client address is read that many entries from the **right** of `X-Forwarded-For` |
| `DOCS_ENABLED` | no | `/docs` and `/openapi.json`. Off in production unless set to `true`; on in development |
| `LOG_LEVEL`, `LOG_JSON` | no | |
| `AI_ENABLED` | must stay `false` | AI is not implemented |

### Frontend (build time, public values only)
| Variable | Notes |
|---|---|
| `VITE_API_URL` | `/api/v1` (same origin) or the full API URL such as `https://api.example.org/api/v1` |

### Landing page (build time)
`VITE_REPO_URL`, `VITE_APP_URL`, `VITE_DOCS_URL`. Empty values hide the matching links.

Never put secrets in `VITE_*` variables: they are embedded in public JavaScript.

## Database migrations
```bash
cd backend
DATABASE_URL=... alembic upgrade head      # apply
alembic current                            # inspect
alembic downgrade -1                       # roll back one step (take a backup first)
```
Run migrations as a pre-deploy step (the Render blueprint and the Docker image both do). Back up before upgrading.

## Public read-only demo
`deploy/render-demo.yaml` is an unverified deployment recipe, not evidence that a public demo is running. See [DEMO.md](DEMO.md) before configuring one. `DEMO_MODE=true` makes the API refuse writes and closes registration, but does not make the service security-audited or suitable for real client data.

## Backend on Render (example)
1. Push the repository to GitHub.
2. Copy `deploy/render.yaml` to the repository root, review plans, then in Render choose **New → Blueprint** and select the repo. It creates the web service, a PostgreSQL database and a persistent disk mounted at `/var/data`.
3. Set `CORS_ORIGINS` to your frontend origin when prompted.
4. Confirm `https://<service>.onrender.com/health` returns `{"status":"ok",...}`.
5. Create your account (leave `ALLOW_REGISTRATION=true` for the first sign-up, then set it to `false` and redeploy), or run the seed only on a throwaway demo instance.

Any other host works the same way: build with `pip install -r requirements.txt`, pre-deploy `alembic upgrade head`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers`, health check `/health`, attach persistent storage, set the variables above.

## Frontend on Vercel
1. Import the repo, set **Root Directory** to `frontend`. `frontend/vercel.json` provides the build settings and the SPA rewrite that makes deep links such as `/findings/123` work.
2. Add `VITE_API_URL=https://api.example.org/api/v1` for Production (and Preview if you want it).
3. Deploy, then add the resulting origin to the backend's `CORS_ORIGINS` and redeploy the backend.

## Landing page on GitHub Pages
1. Repository **Settings → Pages → Source: GitHub Actions**.
2. Optional: **Settings → Secrets and variables → Actions → Variables**: `SITE_REPO_URL`, `SITE_APP_URL`, `SITE_DOCS_URL`. The repo link defaults to this repository.
3. Push to `main`. `.github/workflows/pages.yml` builds `site/` and publishes it at `https://<user>.github.io/<repo>/`. The build uses relative asset paths, so the project sub-path works with no extra configuration (this was verified by serving the build from a sub-directory).

Alternatively deploy `site/` on Vercel with Root Directory `site` (build `npm run build`, output `dist`).

## Custom domains
- **Landing page on GitHub Pages:** Settings → Pages → Custom domain. For an apex domain add the A/AAAA records GitHub documents; for a subdomain add a CNAME to `<user>.github.io`. Enable **Enforce HTTPS** once the certificate is issued. (Check GitHub's current docs for the exact IPs.)
- **Vercel:** Project → Settings → Domains → add the domain and create the DNS record Vercel shows.
- **Backend:** add a custom domain in your host's dashboard, create the CNAME, then update `VITE_API_URL` (rebuild the frontend) and `CORS_ORIGINS`.
- After any domain change, re-check `CORS_ORIGINS`, and the landing page's `VITE_APP_URL`.

## Persistent evidence storage
Evidence files live under `STORAGE_DIR`, and the database stores only their private keys. **If the directory is lost, the files are lost even if the database survives.** Use a persistent volume or disk, never the container's ephemeral filesystem, and never a directory that is web-served. Multiple backend instances need shared storage; the current code supports a local filesystem only (an object-storage backend is on the roadmap).

## Backups and recovery
Back up **both** the database and the evidence directory, together, and encrypt the backups (they contain client data).
```bash
# database
pg_dump --format=custom --file=reportx-$(date +%F).dump "$DATABASE_URL"
# evidence
tar czf evidence-$(date +%F).tar.gz -C "$STORAGE_DIR" .
```
Restore into an empty database and directory:
```bash
createdb reportx_restore
pg_restore --no-owner --dbname=reportx_restore reportx-YYYY-MM-DD.dump
mkdir -p "$STORAGE_DIR" && tar xzf evidence-YYYY-MM-DD.tar.gz -C "$STORAGE_DIR"
DATABASE_URL=... alembic upgrade head      # no-op if the dump is current
```
Test a restore before you need one. Managed PostgreSQL services usually offer scheduled backups; check retention on your plan. Never commit dumps (`.gitignore` excludes them).

## Deployment checklist
- [ ] `ENVIRONMENT=production`, strong unique `SECRET_KEY`, never committed
- [ ] HTTPS everywhere; HSTS at your proxy or host
- [ ] PostgreSQL with a dedicated least-privilege user; not publicly reachable if avoidable
- [ ] Persistent, private storage for `STORAGE_DIR`; backups of database **and** files; a restore tested
- [ ] `CORS_ORIGINS` lists only your real frontend origin(s)
- [ ] `ALLOW_REGISTRATION=false` after your accounts exist
- [ ] `TRUST_PROXY_HEADERS=true` only behind a proxy you control, with `TRUSTED_PROXY_HOPS` set to how many you run
- [ ] `/docs` stays off unless you need it (`DOCS_ENABLED`)
- [ ] Proxy body-size limit >= `MAX_UPLOAD_MB`
- [ ] `/health` monitored; logs collected and reviewed
- [ ] Migrations applied (`alembic current` shows head)
- [ ] Demo data and real data **never** share an instance; the demo is a separate deployment
- [ ] You accept the documented limitations (two-factor is optional per user, per-process rate limits, no malware scanning, no audit)

## Costs and limits to check before choosing plans
These change often; confirm on each provider's pricing page.
- **GitHub Pages:** static only; size and bandwidth soft limits; public repository needed on free plans for Pages.
- **Vercel:** free (Hobby) tier is limited to non-commercial use and has usage quotas; check the current terms.
- **Render / Fly / Railway:** persistent disks and always-on instances usually need a paid plan; free instances may sleep or be limited; free databases may expire. A disk ties the service to one instance.
- **Managed PostgreSQL:** storage, connection and backup-retention limits vary by plan.
- **Domain name** and DNS: yearly fee. TLS certificates are normally free (Let's Encrypt via the host).
