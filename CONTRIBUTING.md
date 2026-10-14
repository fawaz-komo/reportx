# Contributing to ReportX

Thanks for helping. This project handles sensitive material, so correctness and security matter more than speed.

## Ground rules
- **Never commit** secrets, `.env` files, database files or dumps, uploaded evidence, real client data, or real screenshots of engagements. Use the synthetic seed data.
- Do not claim a test passed unless you ran it. Include the commands you ran in the pull request.
- Security issues go through [SECURITY.md](SECURITY.md), not public issues.

## Setup
Follow the [README](README.md#quick-start). Install `backend/requirements-dev.txt`.

## Workflow
1. Open or find an issue first for anything larger than a small fix.
2. Branch from `main`: `feature/short-name` or `fix/short-name`.
3. Keep changes focused. Add or update tests with the code.
4. Run the checks below, then open a pull request using the template.

## Checks
```bash
cd backend && pytest
cd frontend && npm run typecheck && npm run lint && npm test && npm run build
cd site && npm run build && npm test
```
Database changes need an Alembic migration (`alembic revision --autogenerate -m "..."`, then review it). Run the suite against PostgreSQL too when touching models or queries (`TEST_DATABASE_URL`).

## Code expectations
- Every data endpoint must go through the access helpers so records stay scoped to their owner; add a cross-user test for any new endpoint.
- Validate input with Pydantic; return errors in the standard envelope.
- Do not delete graph-endpoint records with bulk `DELETE` queries (it bypasses integrity hooks).
- Frontend: no mock data fallbacks; show real loading, empty and error states; keep forms accessible.
- No AI calls or AI-looking placeholder text.

## Commit messages
Short imperative summary, details in the body. Reference issues (`Fixes #12`).

By contributing you agree your work is released under the project's license (see the README).
