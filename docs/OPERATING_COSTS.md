# Operating costs

| Candidate records | Required monthly service and AI API fees | Starting capacity to validate |
| --- | --- | --- |
| 20,000 | $0 on an existing host | 4–8 CPU cores, 16 GB RAM, SSD with room for PostgreSQL, models and backup staging |
| 100,000 | $0 on an existing host | 8 or more CPU cores, 32 GB RAM, SSD sized after the pilot |

These are capacity assumptions, not measured sizing guarantees. OCR volume,
model size, concurrent inference and the number of vector chunks affect the
hardware requirement. Local processing avoids per-document API fees. External
providers are optional and must be configured for a genuinely free endpoint
if the zero-fee constraint applies.

Electricity, backup media, host hardware, existing OneDrive storage and
organization-operated SMTP or network infrastructure are outside the $0
software/API estimate. To estimate electricity, multiply average host power
in kilowatts by monthly hours powered on and your local electricity rate.
