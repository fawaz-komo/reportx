# Installation guide

## Requirements
Python 3.11+, Node.js 20.19+ (or 22.12+), Git. Optional: PostgreSQL 14+, Docker.

## 1. Backend
```bash
cd backend
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
```
Edit `.env`. For local use the defaults work (SQLite in `backend/data/`). Set a stable `SECRET_KEY` if you do not want to sign in again after every restart:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```
Create the schema and start the API:
```bash
alembic upgrade head
uvicorn app.main:app --reload       # http://127.0.0.1:8000, interactive docs at /docs, health at /health
```
### PostgreSQL instead of SQLite
```bash
createdb reportx     # or any equivalent
# .env
DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@localhost:5432/reportx
alembic upgrade head
```
## 2. Frontend
```bash
cd frontend
cp .env.example .env
npm install
npm run dev          # http://localhost:5173 (proxies /api to the backend on port 8000)
```
## 3. First use
Open http://localhost:5173, create an account, then create an assessment. For a guided tour with synthetic data, run `python -m scripts.seed` in `backend/` and sign in with the printed credentials. The command prints a password only when it creates the demo account; if the account already exists, it leaves it unchanged. Never run the seed against a database containing real client data.

ReportX is for authorized testing only. Use synthetic data while evaluating it; it has not had an independent security audit. For the optional operator-run read-only demo recipe, see [DEMO.md](DEMO.md); no public demo availability is implied.

## 4. Landing page (optional)
```bash
cd site && npm install && npm run dev      # or: npm run build && npm test
```
## 5. Run the tests
See the README "Tests" section.

## Troubleshooting
- *"Cannot reach the ReportX server"*: the backend is not running, or `VITE_DEV_PROXY_TARGET` points elsewhere.
- *Signed out after restarting the backend*: `SECRET_KEY` is empty, so a new key is generated each start.
- *CORS errors in the browser*: add the exact frontend origin to `CORS_ORIGINS`.
- *Uploads rejected*: only allow-listed types are accepted, and files must match their extension and stay under `MAX_UPLOAD_MB`.
