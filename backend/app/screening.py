import re
from datetime import UTC, datetime
from typing import Any

from app.resume_rules import contains

YEARS_RANGE = re.compile(r"\b((?:19|20)\d{2})\s*(?:–|—|-|to)\s*((?:19|20)\d{2}|present)\b", re.IGNORECASE)


def timeline_findings(employment: list[str]) -> list[dict[str, Any]]:
    ranges = []
    current_year = datetime.now(UTC).year
    for entry in employment:
        for dates in YEARS_RANGE.finditer(entry):
            start = int(dates[1])
            end = current_year if dates[2].lower() == "present" else int(dates[2])
            ranges.append((start, end, entry))
    ranges.sort()
    findings = []
    previous: tuple[int, int, str] | None = None
    for start, end, entry in ranges:
        if end < start:
            findings.append({"kind": "Reversed employment dates", "evidence": [entry]})
            continue
        if previous:
            if start < previous[1]:
                findings.append({"kind": "Possible overlapping employment",
                                 "evidence": [previous[2], entry]})
            elif start - previous[1] >= 2:
                findings.append({"kind": "Possible employment gap",
                                 "evidence": [previous[2], entry]})
        if previous is None or end > previous[1]:
            previous = (start, end, entry)
    return findings


def assessments_for(
    requirements: list[dict[str, Any]], evidence_lines: list[str]
) -> tuple[int, list[dict[str, Any]]]:
    score = 0
    assessments = []
    for requirement in requirements:
        term = str(requirement["text"])
        evidence = next((line for line in evidence_lines if contains(line, term)), None)
        is_negated = bool(evidence and re.search(
            r"\b(?:no|not|without|limited|seeking)\b.{0,32}" + re.escape(term),
            evidence, re.IGNORECASE,
        ))
        if evidence and not is_negated:
            score += 2 if requirement["mandatory"] else 1
            status = "met"
        elif evidence:
            status = "partially met" if contains(evidence, "limited") else "unverified"
        else:
            status = "unverified"
        assessments.append({**requirement, "status": status, "evidence": evidence})
    return score, assessments


def screening_for(
    profile: dict[str, Any], assessments: list[dict[str, Any]]
) -> dict[str, Any]:
    employment = [str(entry) for entry in profile.get("employment", [])]
    supported = [str(item["text"]) for item in assessments if item["status"] == "met"]
    unverified = [str(item["text"]) for item in assessments if item["status"] != "met"]
    questions = [
        {"question": f"Describe a recent assignment where you used {item['text']}. "
                     "What did you do personally and how did you verify the outcome?",
         "strong": "Identifies the setting, individual responsibilities, recent example, "
                   "verification steps and a concrete outcome.",
         "weak": "Provides general claims or cannot distinguish personal work from team work."}
        for item in assessments[:10]
    ]
    findings = timeline_findings(employment)
    for skill in profile.get("skills", []):
        if not any(contains(entry, str(skill)) for entry in employment):
            findings.append({"kind": "Skill lacks employment context", "evidence": [str(skill)]})
    return {"findings": findings, "questions": questions,
            "summary": {"supported": supported, "verify": unverified}}
