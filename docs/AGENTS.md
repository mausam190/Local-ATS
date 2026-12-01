# AGENTS.md: Project rules for the ATS build

## Project
Free, self-hosted, AI-powered Applicant Tracking System. Requirements: docs/PRD.md.

## Read first, every session
1. docs/PROJECT_STATE.md  2. docs/TASKS.md  3. git log --oneline -20
Then continue from the first unchecked task. Never re-plan from scratch.

## Non-negotiables
- Only free/open-source tools. No paid services.
- LLM calls go ONLY through the LLMProvider interface (Ollama default; OpenAI-compatible endpoints configurable; LLM can be disabled).
- Never store original resume files. Stream to temp, extract, delete in finally.
- Never fabricate candidate qualifications. Never auto-reject. Missing info = "unverified".
- No real PII in repo, tests, or logs. Use synthetic data only.
- Never commit secrets. Add every setting to .env.example.

## Commands
- `make check`  : lint + typecheck + all tests + build (must be green before any commit)
- `make up` / `make down` : docker compose
- `make test-backend`, `make test-frontend`, `make e2e`
- `make seed-synthetic` : generate synthetic resumes

## Workflow rules
- Tests are written with the code. Run `make check` after every task.
- Fix root causes. Never delete/skip/weaken tests, never hard-code outputs, never swallow exceptions.
- 5 failed attempts at one problem: log in docs/DEBUG_LOG.md, change strategy. 3 failed strategies: mark [!] blocked, note in docs/OPEN_QUESTIONS.md, move on.
- Commit after each completed task. Rewrite docs/PROJECT_STATE.md after each task.
- Record major decisions in docs/DECISIONS.md.

## Conventions
- Backend: FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, ruff, type hints on all public functions.
- Frontend: React + TypeScript + Vite + Tailwind + shadcn/ui + TanStack Query.
- Every API endpoint has an authorization test.
- Jobs are idempotent and resumable; one bad file never stops a batch.