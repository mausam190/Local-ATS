# Testing

Run `make check` for Ruff, mypy, pytest, ESLint, TypeScript, Vitest and the
production frontend build. Local verification passed 81 backend tests, one
frontend unit test, and two live Chromium smoke tests. The test suite uses synthetic documents and
HTTP mocks. It exercises both the disabled backend and model API adapters
without paid calls.

To run Chromium smoke tests, start the application on the expected origin
and run `npm --prefix frontend exec -- playwright install chromium`. Set
ATS_SMOKE_ADMIN_EMAIL and ATS_SMOKE_ADMIN_PASSWORD to a synthetic test
administrator. Then run `npm --prefix frontend run smoke`. Never point
the write smoke tests at the live recruiting database.

## Synthetic data and performance

Generate a 210-resume collection plus duplicates with
`python scripts/generate_resumes.py data/synthetic`. Formats include text
PDF, DOCX, and scanned PDF. Generated files use misleading paths,
synthetic contact information and selected timeline gaps.

To reproduce the indexed Boolean benchmark against a new, migrated
PostgreSQL database, set DATABASE_URL and run
`python scripts/benchmark_search.py --count 20000`. Repeat with
`--count 100000` against a separate empty database.

A local PGlite PostgreSQL verification run measured 9.4 ms p95 at
20,000 candidates and 54.4 ms p95 at 100,000 candidates. These were 40
single-client repetitions of the PRD Boolean query. The figures cover
database query latency on the development machine. Production Compose,
concurrent load, end-to-end hybrid latency and full OCR throughput require
separate measurements on the deployment host.

Before the full import, check a small authorized sample of readable,
scanned, duplicate, and modified documents. Confirm that a repeat sync does
not send unchanged data to a model. Check candidate evidence and
recommendations with recruiters, then record the admin approval.
