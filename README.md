# Warehouse Management System: API

Django REST Framework backend for the WMS take-home.
UI repository: <link to your UI repo>

## Requirements
- Python 3.13 (3.12 also works)

## Setup
    python -m venv venv
    source venv/Scripts/activate      # Windows Git Bash; use venv/bin/activate on Mac/Linux
    pip install -r requirements.txt
    python manage.py migrate --noinput
    python manage.py seed_demo
    python manage.py runserver 127.0.0.1:8000 --noreload

`seed_demo` is safe to re-run: it creates or updates the demo users and never duplicates data.

## Environment variables
See `.env.example`. Key ones: `SQLITE_PATH`, `DATABASE_URL` (hosted Postgres),
`DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`,
and the six `EVAL_*` demo-account variables.

## Local vs hosted
- Local: SQLite file at `SQLITE_PATH` (default `db.sqlite3`).
- Hosted: Postgres via `DATABASE_URL`, served by gunicorn.
- Free hosting may sleep when idle, so the first request can be slow (cold start).

## Roles
admin (everything), auditor (read-only plus dashboard), technician (load and unload).
Permissions are enforced in the API, not just the UI.

## Main endpoints
| Method and path | Who |
| --- | --- |
| GET /health/ | public |
| POST /api/auth/login/, POST /api/auth/logout/, GET /api/auth/me/ | login / any user |
| GET /api/map/, GET /api/shuttle/ | any user |
| POST /api/pallets/load/, POST /api/pallets/unload/ | technician, admin |
| GET /api/dashboard/ | auditor, admin |
| GET, POST /api/users/; PATCH, DELETE /api/users/<id>/; POST /api/users/<id>/password/ | admin |