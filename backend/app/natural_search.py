import re

from app.resume_rules import CERTS, LICENSES, SKILLS, TITLES, contains
from app.states import STATE_NAMES


def interpret_search(text: str) -> dict[str, str | dict[str, str]]:
    filters: dict[str, str] = {}
    terms = []
    states = [code for state, code in STATE_NAMES.items() if contains(text, state)]
    if len(states) == 1:
        filters["state"] = states[0]
    elif states:
        filters["state"] = ",".join(states)
    years = re.search(r"\b(\d{1,2})\+?\s+years?", text, re.IGNORECASE)
    if years:
        filters["min_experience"] = years[1]
    vocabulary =(*SKILLS, *CERTS, *LICENSES, *(alias for _, aliases in TITLES.values() for alias in aliases))
    for term in dict.fromkeys(vocabulary):
        if contains(text, term) or contains(text, term + "s"):
            terms.append(f'"{term}"')
    if not terms:
        skip = {"find", "show", "me", "candidates", "candidate", "with", "in", "for", "who",
                "have", "and", "or", "at", "least", "years", "of", "experience"}
        remaining = re.sub(r"\b(?:" + "|".join(STATE_NAMES) + r")\b", " ", text, flags=re.IGNORECASE)
        terms = [f'"{word}"' for word in re.findall(r"[A-Za-z][A-Za-z+.-]+", remaining)
                 if word.lower() not in skip][:12]
    return {"query": " AND ".join(terms), "filters": filters}
