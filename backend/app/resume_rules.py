import re

from pydantic import BaseModel, Field

from app.resume_nlp import resume_entities
from app.states import STATE_CODES

EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<!\d)(?:\+1[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]?\d{3}[ .-]?\d{4}(?!\d)")
CITY_STATE = re.compile(r"^([A-Z][A-Za-z .'-]{1,60}),\s*([A-Z]{2})(?:\s+\d{5})?$")
NAME = re.compile(r"^[^\W\d_][\w.'’-]+(?:\s+[^\W\d_][\w.'’-]+){1,4}$", re.UNICODE)
YEARS = re.compile(r"\b(\d{1,2})\+?\s+years?(?: of)?\s+experience\b", re.IGNORECASE)

TITLES = {
    "Licensed Vocational Nurse": ("Healthcare", ("LVN", "Licensed Vocational Nurse")),
    "Licensed Practical Nurse": ("Healthcare", ("LPN", "Licensed Practical Nurse")),
    "Nursing Assistant": ("Healthcare", ("CNA", "Certified Nursing Assistant")),
    "CT Technologist": ("Healthcare", ("CT Technologist", "CT Tech", "Computed Tomography Technologist")),
    "Radiologic Technologist": ("Healthcare", ("Rad Tech", "Radiologic Technologist", "Radiology Technician")),
    "Registered Nurse": ("Healthcare", ("Registered Nurse", "RN")),
    "Dietitian": ("Healthcare", ("Dietitian", "Registered Dietitian", "Clinical Dietitian", "Registered Dietitian Nutritionist")),
    "Clinical Pharmacist": ("Healthcare", ("Clinical Pharmacist",)),
    "Pharmacist": ("Healthcare", ("Pharmacist",)),
    "Software Engineer": ("IT", ("Software Engineer", "Software Developer")),
    "Systems Administrator": ("IT", ("Systems Administrator", "System Administrator")),
    "Data Analyst": ("IT", ("Data Analyst",)),
    "Medical Assistant": ("Healthcare", ("Medical Assistant",)),
    "Pharmacy Technician": ("Healthcare", ("Pharmacy Technician",)),
    "Customer Service Representative": ("Non-IT", ("Customer Service Representative",)),
    "Warehouse Associate": ("Non-IT", ("Warehouse Associate",)),
    "Administrative Assistant": ("Non-IT", ("Administrative Assistant",)),
    "Cashier": ("Non-IT", ("Cashier",)),
    "Accountant": ("Non-IT", ("Accountant",)),
    "Project Manager": ("Non-IT", ("Project Manager",)),
}
SKILLS = (
    "Acute Care", "Inpatient", "ICU", "Long-Term Care", "Epic", "Cerner", "Medication Administration",
    "IV Therapy", "Wound Care", "Python", "JavaScript", "TypeScript", "SQL", "AWS", "Azure",
    "Docker", "Kubernetes", "Linux", "Bookkeeping", "Microsoft Excel", "Project Management",
)
CERTS = ("BLS", "ACLS", "PALS", "IV Certification", "CompTIA Security+", "PMP", "CPA")
LICENSES = ("LVN", "LPN", "RN", "CNA", "Pharmacist License")
SECTION_NAMES = {
    "employment": {"work experience", "professional experience", "employment", "employment history",
                   "experience", "work history"},
    "education": {"education", "academic background"},
    "skills": {"skills", "technical skills", "clinical skills", "core competencies"},
    "credentials": {"licenses", "certifications", "licenses and certifications", "credentials"},
}


class ParsedResume(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    state: str | None = None
    current_title: str | None = None
    previous_titles: list[str] = Field(default_factory=list)
    industry: str | None = None
    industry_origin: str = ""
    profession: str | None = None
    specialty: str | None = None
    years_experience: int | None = None
    employment: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    licenses: list[str] = Field(default_factory=list)
    software: list[str] = Field(default_factory=list)
    travel_assignment: bool | None = None
    uncertain: list[str] = Field(default_factory=list)


def contains(text: str, phrase: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.IGNORECASE))


def split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    section = "header"
    for line in lines:
        normalized = line.strip(": ").lower()
        label = next((key for key, names in SECTION_NAMES.items() if normalized in names), None)
        if label:
            section = label
            sections.setdefault(section, [])
        else:
            sections[section].append(line)
    return sections


def role_headings(lines: list[str], employment: bool = False) -> list[str]:
    aliases = {alias.casefold(): title for title, (_, names) in TITLES.items() for alias in names}
    roles = []
    for line in lines:
        heading = re.split(r"\s+(?:[-|@\u2013\u2014]|at)\s+|\t", line, maxsplit=1, flags=re.IGNORECASE)[0]
        label = re.match(r"^(?:job title|position|role|title):\s*(.+)$", heading, re.IGNORECASE)
        value = (label[1] if label else heading).strip()
        # A dated employment entry can contain parallel roles separated by a slash.
        dated = employment and bool(re.search(r"\b(?:19|20)\d{2}\b", line))
        entries = value.split("/") if dated else [value]
        for entry in entries:
            alias = entry.strip().casefold()
            if alias in aliases and (len(alias) > 3 or label or dated):
                roles.append(aliases[alias])
    return list(dict.fromkeys(roles))


INDUSTRY_TERMS = {
    "Healthcare": ("patient care", "medication administration", "vital signs", "acute care",
                   "wound care", "patient assessment", "inpatient", "patient safety",
                   "nursing", "LVN", "LPN", "RN", "CNA", "ICU", "BLS", "phlebotomy"),
    "IT": ("network administration", "software development", "Python", "SQL", "Kubernetes",
           "Linux", "TypeScript", "JavaScript", "AWS", "systems administration"),
    "Non-IT": ("bookkeeping", "accounts payable", "accounts receivable", "general ledger",
               "inventory control", "warehouse operations", "order fulfillment", "retail sales",
               "merchandising", "cash handling", "payroll processing"),
}


def classify_industry(text: str, roles: list[str]) -> tuple[str | None, str]:
    sectors = {TITLES[title][0] for title in roles}
    if len(sectors) == 1:
        return sectors.pop(), "Resume role headings"
    if sectors:
        return None, "Conflicting role headings"
    supported = []
    for sector, terms in INDUSTRY_TERMS.items():
        matches = [term for term in terms if contains(text, term)]
        if len(matches) >= 2:
            supported.append((sector, "Resume terminology: " + ", ".join(matches)))
    if len(supported) == 1:
        return supported[0]
    return None, "Conflicting industry evidence" if supported else "Insufficient industry evidence"


def historical_industry(text: str) -> str | None:
    """Replay the pre-separation automatic category for review, never as current evidence."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    sections = split_sections(lines)
    patterns = tuple((alias, title) for title, (_, aliases) in TITLES.items()
                     if title != "Dietitian" for alias in aliases)
    _, titles = resume_entities("\n".join(sections["header"][:8]),
                                "\n".join(sections.get("employment", [])), patterns)
    if not titles:
        mapping = {alias.casefold(): title for alias, title in patterns}
        titles = [mapping[line.casefold()] for line in lines if line.casefold() in mapping]
    return TITLES[titles[0]][0] if titles else None


def parse_rules(text: str) -> ParsedResume:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    sections = split_sections(lines)
    email = EMAIL.search(text)
    phone = PHONE.search(text)
    header_names = [re.split(r"\s*[|\u2022]\s*|,\s*(?:LVN|RN|LPN|CNA|BSN|RD|RDN)\b", line, maxsplit=1,
                             flags=re.IGNORECASE)[0].strip() for line in sections["header"][:4]]
    header_names = [EMAIL.split(PHONE.split(line)[0])[0].strip(" :-") for line in header_names]
    candidate_name = next((line for line in header_names
                           if NAME.fullmatch(line) and 2 <= len(line.split()) <= 4
                           and not any(contains(line, alias)
                                       for _, aliases in TITLES.values() for alias in aliases)
                           and line.lower() not in {"professional summary", "curriculum vitae", "summary of qualifications",
                                                     "contact information", "work experience", "professional experience"}), None)
    location = next((match for line in sections["header"][:10]
                     if (match := CITY_STATE.fullmatch(line)) and match[2] in STATE_CODES
                     and match[1] != candidate_name and match[1].upper() not in LICENSES), None)
    patterns = tuple((alias, title) for title, (_, aliases) in TITLES.items() for alias in aliases)
    entity_name, _ = resume_entities(
        "\n".join(sections["header"][:8]), "\n".join(sections.get("employment", [])), patterns
    )
    if candidate_name is None and entity_name is not None and NAME.fullmatch(entity_name):
        candidate_name = entity_name
    header_roles = role_headings(sections["header"][:10])
    jobs = role_headings(sections.get("employment", []), employment=True)
    possible = header_roles or jobs
    role = possible[0] if len(possible) == 1 else None
    industry, origin = classify_industry(text, possible)
    years = YEARS.search(text)
    skills = [skill for skill in SKILLS if contains(text, skill)]
    specialty = next((entry for entry in ("Acute Care", "Inpatient", "ICU", "Long-Term Care")
                      if entry in skills), None)
    model = ParsedResume(
        name=candidate_name,
        email=email.group().lower() if email else None,
        phone=re.sub(r"\D", "", phone.group())[-10:] if phone else None,
        city=location[1] if location else None,
        state=location[2] if location else None,
        current_title=role,
        previous_titles=[title for title in jobs if role and title != role],
        industry=industry, industry_origin=origin,
        profession=role,
        specialty=specialty,
        years_experience=int(years[1]) if years else None,
        employment=sections.get("employment", []),
        education=sections.get("education", []),
        skills=skills,
        certifications=[cert for cert in CERTS if contains(text, cert)],
        licenses=[license for license in LICENSES
                  if contains("\n".join(sections.get("credentials", [])), license)
                  or re.search(rf"\b{re.escape(license)}\s*,\s*[A-Z]{{2}}\b", text)],
        software=[name for name in ("Epic", "Cerner", "Microsoft Excel") if name in skills],
        travel_assignment=True if contains(text, "travel assignment") else None,
    )
    model.uncertain = [name for name, value in model if value is None or value == []]
    return model
