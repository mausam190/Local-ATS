# Project state

The ATS source is implemented and runnable on a local development host. The
deployment and data-owner acceptance steps remain open. Use INSTALL.md for
startup, TESTING.md for reproduction, and TASKS.md for remaining gates.

## Verified locally

- Authentication, admin/recruiter permissions, password reset and candidate
  retention tests with a disposable database.
- Live Chromium flow through login, PDF upload, job creation, assignment,
  drag-and-drop, reporting and logout.
- Local-folder import, pilot gating, lease recovery, source deletion,
  mocked Graph delta and model adapters. External model use defaults off.
- PostgreSQL migrations, indexed Boolean queries at 20,000 and 100,000
  synthetic rows, and pgvector lookup/cache reuse using a local PGlite
  verification instance. The production configuration uses PostgreSQL.
- Generation of 220 synthetic files including copies, text PDFs, DOCX and
  scanned PDFs. Source files are generated into an ignored or temporary folder.

## Pending acceptance

- Boot the full Compose stack on the target host and verify native PostgreSQL,
  real OCR tools, local Ollama, and encrypted backup/recovery.
- With the organization-owned Microsoft registration and data-owner approval,
  connect the authorized OneDrive folder and complete a limited pilot. Verify
  original links, account reconnect and change synchronization on that account.
- Measure OCR and local-model throughput and concurrent hybrid latency against
  the target hardware. Review extraction and evidence quality with recruiters.
- Configure HTTPS, disk encryption, SMTP, backups, and organization-owned
  deployment access. Keep the bulk-import gate closed until pilot approval.

The Windows environment lacks a working container engine. Rancher Desktop's
WSL dependency failed installation because administrator rights are required.
Native Uvicorn and Vite plus SQLite and PGlite were used for local verification.

OneDrive delta discovery now handles a PDF or DOCX renamed to an unsupported extension. A synthetic Graph regression checks both a paginated initial snapshot and an incremental change. Live account acceptance remains pending.

Windows local mode is available through run-local.ps1. It serves the compiled UI and API together and uses a persistent SQLite database. See INSTALL.md for startup, credentials and optional native tools.
Verified the launcher on Windows with Python 3.13 and Node 26. All 83 backend tests, frontend checks and both live Chromium flows passed. An authenticated hybrid query for Epic returned the synthetic pharmacist on SQLite.

The read-only local OneDrive DB pilot completed with 25 parsed files. A repeat scan skipped all 25 unchanged files. The signed-in pilot table was verified in Chromium. Bulk approval is off. See PILOT_REPORT.md for anonymized field coverage.

Industry, profession and specialty now have separate fields in candidate and pilot views. The local field repair updated 29 existing profiles; a repeat preview reported zero changes. All 88 backend tests, frontend checks and three Chromium smoke tests passed, including five normal Search button cases on SQLite.

The signed-in OneDrive desktop scope and read-only pilot were verified. Repair now evaluates industry separately, shows its source, and previews category transitions. Live changes remain pending the documented apply command. See PILOT_REPORT.md.

Candidate profiles display a responsive resume sheet with full-width experience and education, contact links, skills, and on-demand extracted text. Recruiter actions and uncertainty are separate. Desktop and mobile Chromium checks passed using synthetic data.

Native team mode is opt-in. See TEAM_ACCESS.md for Tailscale-only serving, invitations, Windows tasks, and tested SQLite snapshots. Production cutover requires the owner's admin credentials and backup destination.

Verified team mode with 94 backend tests and the frontend checks. Chromium exercised synthetic accounts on the host's Tailscale IPv4 and MagicDNS addresses, including the invitation flow. Remote-device access, reboot startup and scheduled backup execution await owner setup.
Team administrators can recover access interactively on the host using start-team.ps1 -ResetAdmin. Recovery updates authentication records in one transaction.
Direct team startup serves React and FastAPI from one process on loopback and the active Tailscale IPv4. The root and API health returned HTTP 200 on both addresses and MagicDNS on the host.
