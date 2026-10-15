# Roadmap

## Implemented (v0.2.0)
Accounts and per-user isolation; assessments with archive; findings with CVSS 3.x, CWE and remediations; assets and services; evidence upload, preview and linking; notes with revisions; knowledge graph with confidence levels and editing; reports with Markdown and HTML export; derived dashboard; OpenAPI docs; Alembic migrations; PostgreSQL and SQLite; synthetic demo data; CI.

## Added after v0.2.0
Read-only public demo mode; PDF export (ReportLab, rendered from the same data as Markdown/HTML); Nmap XML import with preview.

## Planned (not built)
- AI-assisted analysis. The structure is prepared (a disabled flag, no calls), but nothing is implemented and the backend rejects `AI_ENABLED=true`. Any future feature must clearly label generated text and never present static text as AI output.
- Multi-factor authentication and refresh tokens
- Team workspaces, roles and sharing
- Import from scanners other than Nmap XML (Nessus, Burp, ZAP, Nuclei); Nmap script (NSE) output is ignored today
- PDF: embedded Unicode fonts, a table of contents and page-break control
- Malware scanning and an object-storage backend for evidence
- Shared rate limiting for multi-instance deployments
- Retest tracking across assessments
- Pickers currently list up to 200 records per type; add search-as-you-type for larger assessments
