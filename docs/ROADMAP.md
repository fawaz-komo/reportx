# Roadmap

## Implemented (v0.2.0)
Accounts and per-user isolation; assessments with archive; findings with CVSS 3.x, CWE and remediations; assets and services; evidence upload, preview and linking; notes with revisions; knowledge graph with confidence levels and editing; reports with Markdown and HTML export; derived dashboard; OpenAPI docs; Alembic migrations; PostgreSQL and SQLite; synthetic demo data; CI.

## Added in v0.3.0
Read-only public demo mode; PDF export (ReportLab, rendered from the same data as Markdown/HTML); Nmap XML import with preview; findings import from Nessus, Burp Suite, OWASP ZAP and Nuclei with preview (see `docs/IMPORTS.md`); optional Google, GitHub and Apple sign-in; light/dark theme; embedded Unicode fonts in PDF export; proxy-aware and per-account rate limiting.

## Unreleased
Two-factor authentication with authenticator apps (TOTP) and recovery codes (see `docs/TWO-FACTOR.md`).

## Planned (not built)
- AI-assisted analysis. The structure is prepared (a disabled flag, no calls), but nothing is implemented and the backend rejects `AI_ENABLED=true`. Any future feature must clearly label generated text and never present static text as AI output.
- Refresh tokens; requiring two-factor for every account; passkeys (WebAuthn)
- Team workspaces, roles and sharing
- More import formats (Qualys, OpenVAS, Nikto, testssl.sh, SARIF); Nmap script (NSE) output and scanner request/response bodies are ignored today
- Import tuning: choose the severity floor in the UI, re-open a finding when a later scan sees it again
- PDF: CJK and emoji glyphs (would need a much larger fallback font), a table of contents and page-break control
- Malware scanning and an object-storage backend for evidence
- Shared rate limiting for multi-instance deployments
- Retest tracking across assessments
- Pickers currently list up to 200 records per type; add search-as-you-type for larger assessments
