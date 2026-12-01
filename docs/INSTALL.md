# Installation

Use an existing machine with Docker Engine and Docker Compose v2. On Windows,
use an open-source WSL-backed container engine with Docker Compose support.
Start with the disabled AI mode to verify the base workflow without downloading
models.

1. Copy .env.example to .env. Generate separate random values for
   POSTGRES_PASSWORD and SESSION_SECRET. Use a session secret of at least 32
   bytes. Set LLM_PROVIDER=disabled for the first check.
2. Run `docker compose up -d --build`.
3. Run `docker compose exec backend python -m app.bootstrap_admin` to
   provision the first administrator. Enter the password at the prompt.
4. Open http://127.0.0.1:8080 and sign in. The browser URL must match ATS_ORIGIN.
5. Use a disposable synthetic folder for the initial import. Set
   RESUME_LOCAL_ROOT and RESUME_PILOT_LIMIT, then run
   `docker compose --profile import up -d`. See the deployment guide for
   production access and pilot approval.

## Developer checks

Install Python 3.11 or later, Node.js 22.12 or later, and GNU Make. In a
virtual environment run `python -m pip install -e './backend[dev]'`.
Run `npm ci` in frontend, then `make check` from the root.

For native development, start PostgreSQL or set DATABASE_URL to a disposable
SQLite URL for basic screens and smoke tests. Set SESSION_SECRET and
ATS_ORIGIN in the process environment. Run the following from the repository
root.

```sh
alembic -c backend/alembic.ini upgrade head
python -m app.bootstrap_admin
uvicorn app.main:app --port 8000
```

In a separate terminal run `npm --prefix frontend run dev -- --port 8080`.
Browser tests use this same origin. See TESTING.md for test credentials.
