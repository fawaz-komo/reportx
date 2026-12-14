# Changelog
All notable changes are recorded here. Format based on [Keep a Changelog](https://keepachangelog.com/); versions follow [SemVer](https://semver.org/).

## [Unreleased]
### Added
- Two-factor authentication: authenticator-app codes (TOTP, RFC 6238) with 10 single-use recovery codes, set up and managed in Settings. Applies to password and provider sign-in. `POST /auth/login` and `POST /auth/oauth/exchange` return a short-lived `mfa_token` challenge instead of a session when it is on; `POST /auth/mfa/verify` finishes sign-in. Codes cannot be reused, attempts are limited per account (`MFA_RATE_LIMIT`), secrets are encrypted with a key derived from `SECRET_KEY`, and turning it on signs out other sessions. See `docs/TWO-FACTOR.md`
- Migration `0004`: `users.mfa_*` columns and `mfa_recovery_codes`
- `e2e/mfa_smoke.py` browser smoke test for the two-factor flow
### Fixed
- Changing your password signed you out with "Your session expired": the page refetched data with the old, now revoked token before switching to the new one

## [0.3.0] - 2026-12-14
### Changed
- PDF export embeds DejaVu Sans and DejaVu Sans Mono (bundled in `backend/app/fonts`, Bitstream Vera / DejaVu licence) instead of the standard PDF fonts, so Latin Extended, Greek, Cyrillic, arrows and most symbols print correctly. Characters with no glyph in those fonts (CJK, emoji) still print as `?`
- Modal closes on Escape even after focus is lost
- Apache-2.0 licence (`LICENSE`, `NOTICE`); CI action versions bumped; ESLint added to the frontend
### Security
- Rate limiting no longer trusts the leftmost `X-Forwarded-For` entry, which a client can set freely. With `TRUST_PROXY_HEADERS`, the address is read `TRUSTED_PROXY_HOPS` entries (default 1) from the right
- Added a per-account sign-in cap (`LOGIN_ACCOUNT_RATE_LIMIT`, default 30 per 15 minutes) so guessing one account from many addresses is throttled. A determined attacker can use it to slow a victim's sign-ins for the window; it throttles, it does not lock
- `/docs` and `/openapi.json` are disabled in production unless `DOCS_ENABLED=true`
### Fixed
- Nmap and scanner imports above 5 MB were rejected by the global request-body limit; imports now accept up to their documented size
- Sign-in card was stretched (the create-account link used the generic `.center` class with `min-height:50vh`) and the form fields had no spacing
- Collapsed sidebar had no way to be reopened; the expand button now stays visible
### Added
- Scanner import: findings from Nessus (`.nessus`), Burp Suite (XML), OWASP ZAP (XML/JSON) and Nuclei (JSON/JSONL) via `POST /imports/scanner` and an Import scan button on Findings. One finding per scanner rule, status `needs_review`, linked to every host or site where it was seen, suggested fixes kept as remediations, unknown hosts added as `discovered`, raw requests/responses/plugin output not imported, re-imports add links without duplicating or overwriting edits. Preview first, defusedxml, 25 MB / 5000 rule / 50000 location caps
- Migration `0003`: `findings.import_key`
- New logo: an X drawn as a small graph (crossing strokes with a node at each end), used in the app, sign-in page, favicon and landing page; it draws itself in on load
- Motion pass: page and list entrance, hover/press feedback, sliding nav indicator, dialog and toast animation, sidebar easing, theme crossfade, and scroll reveal on the landing page. All of it is switched off by `prefers-reduced-motion`
- Light and dark theme: toggle in the top bar, "Match my device" / Light / Dark in Settings, saved per browser, no flash on load, graph colours follow the theme
- Optional sign-in with Google, GitHub and Apple (OAuth 2.0 + PKCE), off unless configured; email/password unchanged. See `docs/SIGN-IN.md`
- Migration `0002`: `oauth_identities`, `oauth_login_codes`, nullable `users.password_hash`
- PDF report export (`GET /reports/{id}/export?format=pdf`) built with ReportLab; text is escaped, links are printed not clickable, no scripts or attachments
- Nmap XML import (`POST /imports/nmap`, dry run by default): preview then confirm, hosts added as `discovered`, existing assets keep their status, no findings created, defusedxml with size/host/port caps
- Read-only public demo mode (`DEMO_MODE`): server refuses writes, one-click `demo-login`, public `/meta`, demo banner and "Try the demo" button
- `deploy/render-demo.yaml` and `docs/DEMO.md`

## [0.2.0] - 2026-10-12
First full-stack release.
### Added
- FastAPI backend with SQLAlchemy, Alembic migrations, PostgreSQL and SQLite support, OpenAPI docs
- Accounts, JWT sessions with revocation, per-owner and per-assessment authorization
- Assessments, findings (CVSS 3.x), remediations, assets, services, evidence upload, notes with revisions
- Knowledge graph with confidence levels and relationship editing
- Reports with Markdown and HTML export
- React + TypeScript frontend wired to the real API (no mock data), accessible dialogs, responsive layout
- Public landing page (`site/`), synthetic demo seed script, CI, Docker and deployment files
### Known limitations
See README: no audit, no MFA, no PDF export, no AI features, per-process rate limiting.

## [0.1.0]
Frontend-only prototype with mock data (superseded).
