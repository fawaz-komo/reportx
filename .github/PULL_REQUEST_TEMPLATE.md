## What and why
<!-- Describe the change and link the issue (Fixes #...). -->

## Checks I actually ran
- [ ] `cd backend && pytest` (and against PostgreSQL if models/queries changed)
- [ ] `cd frontend && npm run typecheck && npm run lint && npm test && npm run build`
- [ ] `cd site && npm run build && npm test` (if the site changed)

## Security checklist
- [ ] New endpoints use the access helpers and have a cross-user test
- [ ] No secrets, real client data, evidence files or database dumps are included
- [ ] Migration added and reviewed (if the schema changed)
- [ ] Docs / changelog updated
