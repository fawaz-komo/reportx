# Changelog
All notable changes are recorded here. Format based on [Keep a Changelog](https://keepachangelog.com/); versions follow [SemVer](https://semver.org/).

## [Unreleased]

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
