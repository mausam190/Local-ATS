# Local DB pilot

Only the approved DB subtree was processed. All values below measure extraction, not independent verification.

| Files found | Parsed | Failed | Profiles | Profiles missing a displayed field | Extra files linked to existing profiles |
|---|---|---|---|---|---|
| 25 | 25 | 0 | 25 | 25 | 0 |

## Field coverage

| Field | Profiles missing |
|---|---:|
| name | 6 |
| email | 4 |
| phone | 2 |
| location | 8 |
| profession | 12 |
| specialty | 24 |
| licenses | 24 |
| years_experience | 24 |

## Anonymized candidate table

The signed-in Administration screen shows the actual values and the full list of fields requiring verification. A present value is a rule-based extraction. Experience is reported only when explicitly stated.

| Candidate | Name | Email | Phone | Location | Profession | Specialty | Licenses | Experience |
|---|---|---|---|---|---|---|---|---|
| Candidate A | missing | present | present | present | present | present | missing | missing |
| Candidate B | present | present | missing | missing | present | missing | missing | missing |
| Candidate C | present | present | present | missing | missing | missing | missing | missing |
| Candidate D | missing | present | present | missing | missing | missing | missing | missing |
| Candidate E | missing | present | present | missing | missing | missing | missing | missing |
| Candidate F | present | present | present | present | present | missing | missing | missing |
| Candidate G | missing | present | present | missing | missing | missing | missing | missing |
| Candidate H | present | present | present | present | missing | missing | missing | missing |
| Candidate I | present | present | present | present | present | missing | missing | missing |
| Candidate J | present | present | present | present | present | missing | missing | missing |
| Candidate K | present | present | present | present | missing | missing | missing | missing |
| Candidate L | present | present | present | present | missing | missing | missing | missing |
| Candidate M | present | present | present | present | present | missing | missing | missing |
| Candidate N | present | present | present | missing | missing | missing | missing | missing |
| Candidate O | missing | present | present | present | missing | missing | missing | missing |
| Candidate P | missing | present | present | present | missing | missing | missing | missing |
| Candidate Q | present | missing | present | present | present | missing | present | missing |
| Candidate R | present | present | present | present | present | missing | missing | missing |
| Candidate S | present | present | present | present | present | missing | missing | missing |
| Candidate T | present | missing | missing | present | present | missing | missing | missing |
| Candidate U | present | present | present | present | present | missing | missing | missing |
| Candidate V | present | present | present | present | present | missing | missing | missing |
| Candidate W | present | present | present | present | present | missing | missing | missing |
| Candidate X | present | missing | present | missing | missing | missing | missing | present |
| Candidate Y | present | missing | present | missing | missing | missing | missing | missing |

Duplicate detection used exact content hashes, unique matching email, or a matching name and phone. Unlinked near-duplicates require human review. The local worker used rules only. Bulk approval remains off.

Repeat discovery skipped all 25 unchanged files and queued zero. Chromium verified that the signed-in pilot table contains 25 rows. No full import was started.

## Shared-folder verification and independent industry preview

The signed-in Windows OneDrive provider registered the configured mount for the
Documents library and the requested remote Database subfolder. Its FullRemotePath
matched the authorized folder, including its parent. The launcher checks this
mapping before starting the worker. This pilot used OneDrive desktop sync.
Microsoft Graph device login and Graph delta were not exercised.

The DB-only read-only pilot examined 25 resumes and obtained readable text from
all 25. One PDF triggered the short-page OCR fallback. Zero short pages had
embedded image evidence of a scanned page. There were zero failures. Repeat sync
queued zero, skipped 25, and left the database at 29 candidates. Bulk is off.

A preview across 29 local profiles proposed 7 newly supported Healthcare and 2
Non-IT classifications, plus capitalization changes for 10 existing labels.
The repair also records classification provenance. Historical labels reconstructed
from retained text are identified as earlier-rule replays. No live profile
changes were applied during this preview.
