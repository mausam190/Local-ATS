# ATS development instructions

Read docs/PRD.md, docs/PROJECT_STATE.md, docs/TASKS.md and the last 20 Git commits at the start of each session. The PRD defines product scope. docs/AGENTS.md defines the required stack. Record any stack changes in docs/DECISIONS.md.

Develop in small vertical slices. Write tests with the code, run make check and verify changed endpoints or UI in a running application. Commit each verified slice. Update PROJECT_STATE and TASKS after each task. Record significant decisions, reproducible bugs and owner-dependent questions in the corresponding docs.

Run on one machine with open-source Docker Compose services. Paid APIs and services are prohibited. Keep candidate data and secrets out of Git. Use synthetic test inputs. External model requests containing resume data require audited admin opt-in and prior PII redaction. Keep original resumes in temporary storage only. Require an authorized completed pilot and explicit admin confirmation before bulk ingestion.
