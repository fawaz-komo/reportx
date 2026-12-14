# ReportX

**From raw evidence to actionable intelligence.** ReportX is an open-source knowledge and evidence platform for penetration testers. It keeps assessments, findings, evidence, assets, services and notes together, connects them in a knowledge graph, and builds reports from your saved data.

> **Status: early release (v0.3.0).** It works end to end and has automated tests, but it has **not had an independent security audit** and should not be described as production-secure. Read [Security](#security) and [SECURITY.md](SECURITY.md) before hosting it for anyone else. **AI features are not implemented** (the backend refuses to enable them).

## Contents
[Features](#features) · [Architecture](#architecture) · [Screenshots](#screenshots) · [Prerequisites](#prerequisites) · [Quick start](#quick-start) · [Backend](#backend-setup) · [Frontend](#frontend-setup) · [Docker Compose](#docker-compose) · [Demo data](#demo-data) · [Tests](#tests) · [Security](#security) · [Deployment](#deployment) · [Contributing](#contributing) · [License](#license)

## Features
Implemented:
- Accounts with Argon2id password hashing; every record is scoped to its owner and assessment on the server
- **Assessments** with scope, objectives, dates, status and archive (archived = read-only)
- **Findings** numbered per assessment (F-001), severity, status, CWE, validated CVSS 3.x vector with computed base score, reproduction steps, references, and remediation items
- **Assets and services** (hosts, domains, applications, APIs, and the ports they expose)
- **Evidence**: secure upload, SHA-256, preview of images and text, authenticated download, linked to findings, assets and services
- **Notes** (Markdown) with revision history and links to other records
- **Knowledge graph**: nodes are real records; relationships carry a confidence level (confirmed, inferred, unverified); filter, search, list view, add and remove relationships
- **Reports**: choose findings, assets, evidence and remediations; preview; export Markdown or HTML
- **Dashboard** derived from stored data (nothing hard-coded)
- REST API under `/api/v1` with pagination, filtering, search, OpenAPI docs at `/docs` (off in production unless `DOCS_ENABLED=true`), Alembic migrations, SQLite for development and PostgreSQL for production

- **Sign-in:** email and password always; optional Google, GitHub and Apple sign-in when you configure them ([docs/SIGN-IN.md](docs/SIGN-IN.md)). Provider sign-in has been tested with mocked and fake providers only, not against the real ones.
- **Two-factor authentication:** each user can turn on authenticator-app codes (TOTP) with single-use recovery codes, for password and provider sign-in alike ([docs/TWO-FACTOR.md](docs/TWO-FACTOR.md)). It is optional per user; administrators cannot require it yet.

Reports export as Markdown, HTML and PDF. The PDF embeds DejaVu fonts, so Latin, Greek, Cyrillic and most symbols print; characters those fonts lack (CJK, emoji) print as `?`. Nmap XML (`nmap -oX`) can be imported into assets and services with a preview step; Findings can be imported from Nessus (`.nessus`), Burp Suite (XML), OWASP ZAP (XML or JSON) and Nuclei (JSON/JSONL) exports, also with a preview step: one finding per scanner rule, marked *Needs review*, linked to the hosts or sites where it appeared. Raw requests, responses and plugin output are not imported. See [docs/IMPORTS.md](docs/IMPORTS.md). These importers were tested with synthetic files written to match each tool's documented format, not with exports from every tool version, so try them on a small real export first.

Planned, **not** implemented: AI-assisted analysis, refresh tokens, required two-factor for all accounts, team sharing, more scanner formats (Qualys, OpenVAS and others), malware scanning, shared rate limiting. See the [roadmap](docs/ROADMAP.md).

## Architecture
```
Browser ── React + TypeScript (Vite) ──► /api/v1 ──► FastAPI ──► SQLAlchemy ──► PostgreSQL (prod) / SQLite (dev)
                                                         └──────► evidence files on a private storage directory
site/  (static landing page, independent of the app and its database)
```
- `backend/`: FastAPI, SQLAlchemy 2, Alembic, Pydantic v2. Authorization lives in `app/services/access.py`; every query is filtered by owner. Graph relationships are stored in one validated edge table; structural links (asset→service, finding→remediation) are derived from foreign keys.
- `frontend/`: React 18, TanStack Query, Cytoscape (loaded only on the graph page). No mock data: when the API is unreachable the UI says so.
- `site/`: static landing page (Vite, no framework). It needs no backend.

## Screenshots
Real screenshots of the running app on synthetic demo data (see [Demo data](#demo-data)):

| | |
|---|---|
| ![Overview](site/public/screens/overview.png) | ![Knowledge graph](site/public/screens/graph.png) |
| ![Finding](site/public/screens/finding-detail.png) | ![Report](site/public/screens/report.png) |

## Prerequisites
Python 3.11+ (developed on 3.13), Node.js 20.19+ or 22.12+ (developed on 22), Git. PostgreSQL 14+ for production-style runs. Docker is optional.

## Quick start
For a clean local setup, use two terminals. The first starts a local SQLite-backed API; the second starts the browser app. Registration creates your own local account. The optional seed creates a separate synthetic account for exploring a populated workspace.

```bash
git clone https://github.com/fawaz-komo/reportx.git reportx && cd reportx
# terminal 1: backend
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && cp .env.example .env
alembic upgrade head
python -m scripts.seed          # optional: synthetic demo data (prints a generated password)
uvicorn app.main:app --reload   # http://127.0.0.1:8000  (docs at /docs)
# terminal 2: frontend
cd frontend && cp .env.example .env && npm install && npm run dev   # http://localhost:5173
```
Open http://localhost:5173 and register. If you ran the seed against this local development database, it prints a generated password when it creates the synthetic demo account; sign in with `demo@reportx.example` and that password. The seed does nothing if the account already exists, so it will not print or recover an existing password. **Never seed a database that contains real client data.** See the [installation guide](docs/INSTALL.md) for troubleshooting and [demo instructions](docs/DEMO.md) for the separately configured, read-only demo deployment recipe.

The application is intended for authorized penetration-testing work only. Use synthetic data while evaluating it; it has not had an independent security audit and is not claimed to be production-secure.

## Backend setup
```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt     # includes test tools
cp .env.example .env                    # edit; never commit .env
alembic upgrade head                    # create or update the schema
uvicorn app.main:app --reload
```
Environment variables are documented in [backend/.env.example](backend/.env.example) and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#environment-variables). In `ENVIRONMENT=production` the app refuses to start without a `SECRET_KEY` of at least 32 characters.

## Frontend setup
```bash
cd frontend
cp .env.example .env     # VITE_API_URL=/api/v1 uses the dev proxy to http://127.0.0.1:8000
npm install
npm run dev              # development
npm run typecheck && npm run lint && npm test && npm run build
```
For a deployment where the frontend and API are on different origins, set `VITE_API_URL` to the full API URL at build time and add the frontend origin to the backend's `CORS_ORIGINS`.

## Docker Compose
```bash
cp deploy/compose.env.example .env     # set POSTGRES_PASSWORD and SECRET_KEY
docker compose up --build              # app on http://localhost:8080
docker compose exec backend python -m scripts.seed   # optional demo data
```
**Note:** the Compose files in this repository were written but could not be run in the environment where they were authored (no Docker daemon). Treat them as a starting point and report problems as issues.

## Demo data
`python -m scripts.seed` creates one demo user and one assessment named `[DEMO] ...`, flagged `is_demo` and shown with a DEMO badge. Everything is invented: reserved documentation IP ranges (`192.0.2.0/24`), `example.test` names, generated placeholder evidence. It is a normal user, so server-side authorization applies to it exactly as to anyone else. `--reset` recreates it. **Never run the seed against a database holding real client data**, and do not put real data in a demo instance.

## Tests
```bash
cd backend && pytest                                           # SQLite
TEST_DATABASE_URL=postgresql+psycopg2://user:pw@host/db pytest  # PostgreSQL (use a throwaway database)
cd frontend && npm run typecheck && npm run lint && npm test && npm run build
cd site && npm run build && npm test
python e2e/smoke.py        # optional browser smoke test; needs a running stack, Playwright and Chromium
python e2e/mfa_smoke.py    # two-factor sign-in in the browser (registration must be open)
```
CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the backend suite on SQLite and PostgreSQL and builds the frontend and the site.

## Security
Implemented: Argon2id hashing; JWT access tokens that are revoked on sign-out and password change; owner and assessment scoping on every query (foreign ids return 404); upload allow-list, signature check, size limit, SHA-256, random private file names; authenticated, sandboxed evidence delivery; validation on all input; rate limits on sign-in, registration and upload; security headers; explicit CORS origins; structured logs without secrets; escaped report output.
Limitations: no independent audit; two-factor is optional per user and cannot be required; no refresh tokens; the token is kept in `sessionStorage`; rate limiting is per process; uploads are not malware-scanned or encrypted by the app; no team sharing. Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## Deployment
A read-only synthetic-data demo mode is described in [docs/DEMO.md](docs/DEMO.md).

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): static frontend and landing page on Vercel or GitHub Pages; Python backend on a host that runs servers (Render config included); PostgreSQL as a separate managed database; persistent storage for evidence; backups; checklist; custom domains. **GitHub Pages cannot run the backend or the database.**

## Repository layout
```
backend/    FastAPI app, migrations (alembic/), tests, scripts/seed.py
frontend/   the application UI (Dockerfile and nginx.conf for container builds)
site/       public landing page (static)
e2e/        browser smoke test
docs/       installation, deployment, license recommendation, roadmap
deploy/     Compose env template, Render blueprints (full and read-only demo)
.github/    CI, Pages workflow, issue and PR templates
```

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). To share whether a workflow worked for you or what blocked setup, use the optional [adoption feedback form](https://github.com/fawaz-komo/reportx/issues/new?template=adoption-feedback.yml). The [maintainer adoption guide](docs/ADOPTION.md) explains how feedback is reviewed without product telemetry.

## License
Licensed under the Apache License 2.0. See [LICENSE](LICENSE).