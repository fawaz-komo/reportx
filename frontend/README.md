# ReportX frontend

**ReportX — From raw evidence to actionable intelligence.**

A graph-first penetration-testing workspace concept for connecting assets, services, findings, evidence, notes, and remediation. This repository is **frontend-only** and currently uses demo data in browser memory.

## Current experience

- Overview dashboard for an active assessment
- Interactive knowledge graph powered by Cytoscape.js
- Findings list with search and severity/status filters
- Evidence, assets, and notes collection views
- Report templates and reporting workflow placeholder
- Quick-create modal and command/search palette
- Responsive dark UI
- No AI features in Phase 1; AI assistance is intentionally deferred to Phase 2

## Requirements

- Node.js 20+ recommended
- npm

## Run locally

```bash
npm install
npm run dev
```

Open the local URL printed by Vite.

## Build

```bash
npm run build
npm run preview
```

## Stack

- React + TypeScript + Vite
- Cytoscape.js for graph visualization
- Lucide React for icons
- CSS custom properties and responsive styles

## Backend integration plan

Suggested backend: FastAPI + Pydantic + SQLite initially, with a migration path to PostgreSQL. Keep the API contract documented and validated before implementing persistent storage.

Suggested resource model:
- `Assessment`
- `Asset`
- `Service`
- `Finding`
- `Evidence`
- `Note`
- `Remediation`
- `Relationship` (source ID, target ID, relationship type, confidence, provenance)

Suggested endpoints:
- `GET/POST /api/assessments`
- `GET/POST /api/assets`
- `GET/POST /api/services`
- `GET/POST /api/findings`
- `GET/POST /api/evidence`
- `GET/POST /api/notes`
- `GET/POST /api/remediations`
- `GET/POST /api/relationships`
- `GET /api/graph?assessment_id=...`
- `POST /api/reports` and `GET /api/reports/{id}/export`

For graph edges, keep confidence/provenance explicit (for example `confirmed`, `inferred`, `unverified`) and preserve links back to evidence. Avoid treating inferred attack paths as confirmed facts.

## Frontend state today

- Data is hard-coded demo data in `src/App.tsx`.
- Create actions are in-memory and reset on refresh.
- Upload, export, settings, notifications, and report generation are UI placeholders; they do not yet call a server.
- No authentication, server storage, AI provider, or external API is configured.
- The logo is intentionally a temporary geometric branch mark; replace it when the final ReportX identity is ready.

## Suggested next steps

1. Review the UI and workflows.
2. Agree on API schemas and data relationships.
3. Add API client functions and loading/error states.
4. Implement persistence, file storage, authentication and report export.
5. Add audit trail and authorization checks.
6. Add optional AI copilot features in Phase 2, with evidence-grounded outputs and user review.
