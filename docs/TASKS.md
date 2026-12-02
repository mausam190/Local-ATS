# Tasks

- [x] 0. Scaffold, Compose source, checks, CI, pre-commit and project records
- [x] 1. Authentication, roles, password reset and audit
- [x] 2. PostgreSQL models, migrations and durable job queue
- [~] 3. Local and OneDrive connectors, incremental sync and progress. Real Graph access needs approved credentials.
- [~] 4. Resume ingestion, OCR, uncertainty, LLM provider/cache and duplicates. Deployment OCR and real local-model checks are pending.
- [x] 5. Boolean, filtered, saved, natural-language and hybrid search. Production scale/load acceptance is tracked in Phase 12.
- [x] 6. Vacancy management, confidential fields and job description extraction
- [x] 7. Evidence-based matching, overrides, screening and resume audit. Recruiter quality review remains part of the pilot.
- [x] 8. Per-job pipeline, interview scheduling, notes, reminders and activity
- [x] 9. Dashboard, analytics and CSV/Excel exports
- [x] 10. Responsive frontend, dark mode and loading, error and empty states
- [~] 11. Security tests, retention and encrypted backup tooling. Production transport, disk encryption and a restore drill are pending.
- [~] 12. Synthetic fixtures, scale benchmarks, pilot and handover. Installation and user documentation are present. The authorized OneDrive pilot, native host validation, and production deployment require organization access.

- [x] 3a. Handle supported-to-unsupported file renames during OneDrive delta sync and verify paginated discovery with synthetic Graph responses.

- [x] Add native Windows SQLite demo launcher, migrations, synthetic candidates and persistent admin login.

- [x] Run the DB-only local synced folder pilot, verify the review table and unchanged-file skip, and publish anonymized counts. Further folders await explicit admin approval.

- [x] Correct title and location mapping, migrate and repair retained profiles, and verify normal Boolean search end to end on Windows/SQLite.

- [x] Verify the shared folder through Windows OneDrive, repeat its restricted pilot, and test independent industry classification and filtered Boolean search.

- [x] Replace the compressed candidate detail grid with a readable resume and verify source text on demand.

- [x] Add native Tailscale team mode, scoped firewall and scheduled-task installers, private account invitations and SQLite backup/restore verification.
- [x] Recover a team administrator locally and disable demo access.
- [x] Replace loopback proxy startup with direct Tailscale and local listeners.
