# User guide

## Recruiters

- Open **Candidates** to search by terms, exact phrases, Boolean logic or
  filters. Enter a sentence and select **Interpret query** to edit the
  resulting search. Save frequently used criteria from the same screen.
- Open candidates to check extracted fields, source links and statements
  awaiting verification. Edit inaccuracies or add a note or reminder.
- Use **Job openings** to create a vacancy. Enter the description and review
  the extracted requirements before using recommendations. Mandatory and
  preferred requirements can be edited individually.
- In **Candidate matches**, review the verbatim source evidence and
  unverified requirements. Open screening to inspect timeline flags,
  interview questions, and the submission summary. Record overrides with
  a reason. Recommend and advance candidates only after human review.
- Add a candidate to a job from the candidate profile. Move an application
  between stages by dragging its card or using its stage dropdown.
- Use **Reports** for submissions, interviews, offers, placements, job
  progress and export. Pipeline counts follow recruiter-recorded activity.

## Administrators

Open **Administration** to create users, review import counters, and control
external model access. Client and facility fields are visible to admins.
Original OneDrive links require separate access to the Microsoft source.

Imports begin in pilot mode. Choose the authorized source and file limit
before the initial scan. Check the worker logs and review the results in
candidate search. Select **Approve bulk import** for the reviewed source in
**Administration**, or run `python -m app.worker approve-bulk` in the configured
worker environment and authenticate as an administrator. The application
records approval in the audit log.

## Repair imported candidate fields on Windows

After starting the updated local ATS to migrate the database, open PowerShell in the
project directory. Preview the change count, then apply it:

```powershell
.\.venv\Scripts\python.exe -m app.repair_profiles
.\.venv\Scripts\python.exe -m app.repair_profiles --apply
```

The command defaults to the local SQLite database and honors an explicitly
configured DATABASE_URL. It reads active stored resume text, updates the existing
profiles and their search text, and preserves recruiter corrections. A candidate
with conflicting title evidence across documents needs review. Each profile's
Resume details section lists fields that need verification.

Industry can come from supported job headings or corroborating resume terminology. A profession marked Needs review can still have an industry. Expand Advanced filters to combine Industry with a Boolean query. Open the profile to see its industry source and available classification history. Recruiter corrections take precedence.
