# Roadmap

## Implemented (v0.2.0)
Accounts and per-user isolation; assessments with archive; findings with CVSS 3.x, CWE and remediations; assets and services; evidence upload, preview and linking; notes with revisions; knowledge graph with confidence levels and editing; reports with Markdown and HTML export; derived dashboard; OpenAPI docs; Alembic migrations; PostgreSQL and SQLite; synthetic demo data; CI.

## Planned (not built)
- AI-assisted analysis. The structure is prepared (a disabled flag, no calls), but nothing is implemented and the backend rejects `AI_ENABLED=true`. Any future feature must clearly label generated text and never present static text as AI output.
- PDF export (needs a reliable renderer; today use the browser's Print to PDF on the HTML export)
- Multi-factor authentication and refresh tokens
- Team workspaces, roles and sharing
- Import from common scanner formats
- Malware scanning and an object-storage backend for evidence
- Shared rate limiting for multi-instance deployments
- Retest tracking across assessments
- Pickers currently list up to 200 records per type; add search-as-you-type for larger assessments
