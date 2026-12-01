# Debug log

## Frontend dependency advisories

The first lockfile included Vitest 3 and npm reported advisories. A coordinated
upgrade to Vitest 5, Vite 8 and React plugin 6 required a clean package directory
to resolve peers. The regenerated lockfile passed npm ci, audit, lint, type
checks, unit tests and production build.

## Browser smoke could not reach the correct server

An earlier Vite process held the project's dev lock and an earlier Uvicorn
process held the selected port. A retry started an isolated frontend/backend
pair with explicit origins, separate ports and a fresh synthetic admin
database. The smoke test verifies health and signs in, uploads a PDF, creates
and moves an application, opens reports, and signs out.

## Boolean SQL assertion counted parameter names

The compiler test matched both the function and bound parameter names.
It now checks function call syntax and independently verifies the five
bound phrase values.

## Windows container host prerequisite

Installing the container runtime failed on its WSL dependency because the
installer required administrator privileges. Direct server tests and a
temporary PGlite instance covered application flows and PostgreSQL SQL.
GitHub Actions config includes the native Compose smoke for a Linux runner.

## Renamed OneDrive resume remained active

Discovery discarded unsupported filenames, leaving an earlier supported revision active. Incremental discovery now emits a removal by item ID, and initial snapshots discard superseded entries across pages.

## Word file format disagreed with extension

The pilot contained a DOC-named Open XML document and binary Word documents. The extractor now checks the ZIP signature before choosing a Word parser. A synthetic DOCX with a DOC extension covers the mismatch.

## A credential appeared under Location and an industry under Profession

The parser accepted arbitrary uppercase pairs as states and assigned the industry dictionary value to profession. Address parsing now validates state codes, and occupation matching uses title headings and employment entries. The existing SQLite Boolean compiler passed all five reported cases through the Search button.

## Industry disappeared when no exact profession survived repair

The prior migration added a nullable industry. The repair required a complete industry/title/profession tuple, clearing industry whenever the title was unresolved. Replaying the previous classifier reproduced Healthcare for a pilot record whose database and API returned null and whose list displayed Unverified. The repair now reconciles industry independently and labels reconstructed provenance.
