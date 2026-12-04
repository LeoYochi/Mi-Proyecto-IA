# Repository Guidelines

## Project Structure & Module Organization
- `frontend/src/`: Vue 3/Vuetify 3 SPA. Screens live in `views/`; `router.js` defines navigation and guards; `api.js` centralizes native Fetch and authentication.
- `backend/app/`: FastAPI application. `main.py` handles M01 identity, `management.py` handles roles/workshops, and `m02.py` handles clients/vehicles. Shared configuration, SQLAlchemy models, and validation live alongside them.
- `backend/alembic/versions/`: versioned database migrations.
- `backend/tests/` and `frontend/tests/`: pytest and Playwright suites.
- `docs/`: module specifications and examples. Workshop photos use `backend/uploads/workshops/`; imported postal data uses `backend/data/`. Both directories are ignored.

## Build, Test, and Development Commands
Run MySQL from the repository root:
```powershell
docker compose --env-file backend/.env up -d --wait mysql
```
From `backend/`, using its virtual environment:
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
.\.venv\Scripts\python.exe -m pytest -q
```
From `frontend/`, run `npm install`, `npm run dev`, `npm run build`, or `npm run test:e2e`. Vite proxies `/api` to port 8000.

## Coding Style & Naming Conventions
Use four-space Python indentation and snake_case functions/modules. Follow existing two-space JavaScript/Vue indentation, single quotes, and `<script setup>` composition. Name Vue components in PascalCase. Keep interface text in Spanish. Use Vuetify components and the shared Fetch client. No formatter or linter is currently configured.

## Testing Guidelines
Name backend tests `test_*.py` and browser tests `*.spec.js`. Cover authorization, workshop isolation, validation, duplicate handling, soft deletion, and migration compatibility. No numeric coverage threshold is configured. Set `$env:RUN_MYSQL_TESTS='1'` for live MySQL checks against a migrated, seeded database. Playwright starts/reuses Vite; install its browser or set `$env:PLAYWRIGHT_CHROME='1'` for installed Chrome. API-backed identity tests additionally require `E2E_EMAIL` and `E2E_TOTP_CODE`.

## Commit & Pull Request Guidelines
This checkout has no Git history available to establish conventions. Use concise imperative messages, such as `Add M02 vehicle validation`. PRs should explain behavior, reference relevant issues, list verification results, describe migrations, and include screenshots for UI changes.

## Security & Configuration
Preserve existing `backend/.env`; use `.env.example` for setup and never commit secrets. Derive workshop ownership from authenticated users and enforce authorization in FastAPI. Preserve audit logging and soft deletion. Change schemas through Alembic rather than runtime `create_all`.
