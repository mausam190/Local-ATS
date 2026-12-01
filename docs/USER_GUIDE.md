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
