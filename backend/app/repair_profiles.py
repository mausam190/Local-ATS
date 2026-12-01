"""Repair classification and contact-header fields from retained local text."""
import argparse
from collections import Counter
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.candidates import refresh_search_text
from app.recruitment import Candidate, SourceFile
from app.resume_rules import historical_industry, parse_rules
from app.settings import database_url, make_sessions

GROUPS = (("industry",), ("current_title", "profession"), ("city", "state"), ("specialty",), ("name",))


def repair(db: Session, transitions: Counter[tuple[str, str]] | None = None) -> tuple[int, int]:
    scanned = changed = 0
    active = select(SourceFile.candidate_id).where(SourceFile.deleted_at.is_(None),
                                                   SourceFile.suppressed.is_(False))
    for candidate in db.scalars(select(Candidate).where(Candidate.id.in_(active)).with_for_update()):
        scanned += 1
        texts = db.scalars(select(SourceFile.extracted_text).where(
            SourceFile.candidate_id == candidate.id, SourceFile.deleted_at.is_(None),
            SourceFile.suppressed.is_(False))).all()
        profiles = [parse_rules(value).model_dump() for value in texts if value and value.strip()]
        profile = dict(candidate.profile)
        if "industry_origin" not in profile:
            old_label = profile.get("industry") or profile.get("profession")
            if old_label in {"Healthcare", "healthcare", "IT", "Non-IT", "non-IT"}:
                profile["previous_industry"] = f"Stored automatic category: {old_label}"
            else:
                replayed = sorted({label for value in texts if value
                                   if (label := historical_industry(value))})
                if replayed:
                    profile["previous_industry"] = "Earlier automatic rule replay: " + ", ".join(replayed)
        origins = sorted({p["industry_origin"] for p in profiles})
        sectors = {p["industry"] for p in profiles if p["industry"]}
        profile["industry_origin"] = ("Conflicting sources" if len(sectors) > 1 else
                                      "; ".join(origins) or "Insufficient industry evidence")
        uncertain = set(profile.get("uncertain", []))
        prior_industry = candidate.industry
        before = (candidate.profile, candidate.search_text,
                  tuple(getattr(candidate, k) for group in GROUPS for k in group if k != "current_title"))
        for group in GROUPS:
            alternatives = {tuple(p[k] for k in group) for p in profiles if all(p[k] for k in group)}
            agreed = next(iter(alternatives)) if len(alternatives) == 1 else (None,) * len(group)
            for key, value in zip(group, agreed, strict=True):
                profile[key] = value
                effective = candidate.corrections.get(key, value)
                if key != "current_title":
                    setattr(candidate, key, effective)
                if effective:
                    uncertain.discard(key)
                else:
                    uncertain.add(key)
        profile["uncertain"] = sorted(uncertain)
        candidate.profile = profile
        refresh_search_text(db, candidate)
        after = (profile, candidate.search_text,
                 tuple(getattr(candidate, k) for group in GROUPS for k in group if k != "current_title"))
        if transitions is not None and prior_industry != candidate.industry:
            def category(value: str | None) -> str:
                if value is None:
                    return "Unverified"
                return value if value in {"healthcare", "Healthcare", "non-IT", "Non-IT", "IT"} else "Other"
            transitions[category(prior_industry), category(candidate.industry)] += 1
        changed += before != after
    return scanned, changed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit changes. Default is preview.")
    args = parser.parse_args()
    local = Path(__file__).resolve().parents[2] / "data/local/ats.sqlite3"
    url = database_url()
    if url is None and not local.is_file():
        raise SystemExit("Start the local ATS first or configure DATABASE_URL.")
    with make_sessions(url or f"sqlite:///{local.as_posix()}")() as db:
        if db.get_bind().dialect.name == "sqlite":
            db.execute(text("BEGIN IMMEDIATE"))
        transitions: Counter[tuple[str, str]] = Counter()
        scanned, changed = repair(db, transitions)
        if args.apply:
            db.commit()
        else:
            db.rollback()
    for (prior, proposed), count in sorted(transitions.items()):
        print(f"{prior} -> {proposed}: {count}")
    print(f"{'Applied' if args.apply else 'Preview'}: {scanned} profiles inspected, {changed} changed.")


if __name__ == "__main__":
    main()
