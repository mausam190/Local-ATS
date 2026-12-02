# Installation

## Windows local demo

From PowerShell in the project directory run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-local.ps1
```

Open http://127.0.0.1:8080 once Uvicorn reports that it is running. Sign in as
`admin@example.test`. To display the generated password, run the following in
another PowerShell window in the same directory under the same Windows account:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-local.ps1 -ShowLogin
```

First launch downloads dependencies, builds the frontend, migrates SQLite and
imports three fictional DOCX resumes. The frontend and API share one loopback
server. Press Ctrl+C in the server window to stop it. Run the same command
to restart. Records and edits persist in `data/local/ats.sqlite3`. Windows
protects the saved login in `data/local/admin.xml` for the launching user.
Each restart requires a fresh browser sign-in.

If prerequisites are missing, install **Python 3.13 (Windows installer, 64-bit)**
from [python.org](https://www.python.org/downloads/windows/) with pip and the
Python launcher, and **Node.js 24 LTS (Windows x64 MSI)** from
[nodejs.org](https://nodejs.org/en/download) with npm. Reopen PowerShell.
The launcher manages the project virtual environment and npm dependencies.

Local mode uses rule-based extraction. Hybrid searches use keyword and
Boolean matching. Text PDFs and DOCX uploads work with the installed Python
dependencies. On Windows, scanned PDFs can use bundled local OCR and binary DOC files use a
local Word decoder. Image uploads require Tesseract. To connect a locally
synced folder, set RESUME_LOCAL_ROOT and RESUME_PILOT_FOLDER in the ignored
.env file and restart the launcher. The worker inspects only the pilot subtree
until an administrator reviews its results and confirms Run full import.
In Administration, expand Pilot candidates to review fields and uncertainty.
The worker checks for changes every minute and processes one file at a time
in folder order. Retry failed files from the per-file error list after resolving
sync or access problems. This loopback setup is for one PC.

## Docker Compose installation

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

For a Windows OneDrive shortcut, set RESUME_SHARED_FOLDER to its library-relative path in the ignored .env, in addition to RESUME_LOCAL_ROOT and RESUME_PILOT_FOLDER. The launcher compares the local mount and its full remote path in the signed-in user's OneDrive registry. If the scope cannot be verified, open the authorized folder in the SharePoint web library, choose Add shortcut to My files, and sign in to OneDrive desktop with the same work account.

For Windows multi-user access over Tailscale, follow [Team access](TEAM_ACCESS.md).
