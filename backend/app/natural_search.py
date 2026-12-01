import re

from app.resume_rules import CERTS, LICENSES, SKILLS, TITLES, contains

STATE_NAMES = {
    "Alabama":"AL", "Alaska":"AK", "Arizona":"AZ", "Arkansas":"AR", "California":"CA",
    "Colorado":"CO", "Connecticut":"CT", "Delaware":"DE", "Florida":"FL", "Georgia":"GA",
    "Hawaii":"HI", "Idaho":"ID", "Illinois":"IL", "Indiana":"IN", "Iowa":"IA", "Kansas":"KS",
    "Kentucky":"KY", "Louisiana":"LA", "Maine":"ME", "Maryland":"MD", "Massachusetts":"MA",
    "Michigan":"MI", "Minnesota":"MN", "Mississippi":"MS", "Missouri":"MO", "Montana":"MT",
    "Nebraska":"NE", "Nevada":"NV", "New Hampshire":"NH", "New Jersey":"NJ", "New Mexico":"NM",
    "New York":"NY", "North Carolina":"NC", "North Dakota":"ND", "Ohio":"OH", "Oklahoma":"OK",
    "Oregon":"OR", "Pennsylvania":"PA", "Rhode Island":"RI", "South Carolina":"SC",
    "South Dakota":"SD", "Tennessee":"TN", "Texas":"TX", "Utah":"UT", "Vermont":"VT",
    "Virginia":"VA", "Washington":"WA", "West Virginia":"WV", "Wisconsin":"WI", "Wyoming":"WY",
}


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
