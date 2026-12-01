# Recruiting ATS

A self-hosted recruiting workspace for importing resumes, searching candidates,
managing vacancies, and reviewing evidence before moving applicants through a
job pipeline.

- [Install and run](docs/INSTALL.md)
- [Deploy and connect OneDrive](docs/DEPLOY.md)
- [Recruiter and administrator guide](docs/USER_GUIDE.md)
- [Testing and benchmarks](docs/TESTING.md)
- [Operating costs](docs/OPERATING_COSTS.md)
- [Maintenance and recovery](docs/MAINTENANCE.md)
- [Implementation status](docs/PROJECT_STATE.md)

Docker Compose is the production layout. A local development run can use a
disposable SQLite database for basic flows. PostgreSQL is required for indexed
full-text retrieval and semantic vectors.
