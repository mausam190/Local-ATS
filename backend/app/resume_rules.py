import re

from pydantic import BaseModel, Field

from app.resume_nlp import resume_entities

EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<!\d)(?:\+1[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]?\d{3}[ .-]?\d{4}(?!\d)")
CITY_STATE = re.compile(r"^([A-Z][A-Za-z .'-]{1,60}),\s*([A-Z]{2})(?:\s+\d{5})?$")
NAME = re.compile(r"^[^\W\d_][\w.'’-]+(?:\s+[^\W\d_][\w.'’-]+){1,4}$", re.UNICODE)
YEARS = re.compile(r"\b(\d{1,2})\+?\s+years?(?: of)?\s+experience\b", re.IGNORECASE)

TITLES = {
    "Licensed Vocational Nurse": ("healthcare", ("LVN", "Licensed Vocational Nurse")),
    "Licensed Practical Nurse": ("healthcare", ("LPN", "Licensed Practical Nurse")),
    "Nursing Assistant": ("healthcare", ("CNA", "Certified Nursing Assistant")),
    "CT Technologist": ("healthcare", ("CT Technologist", "CT Tech", "Computed Tomography Technologist")),
    "Radiologic Technologist": ("healthcare", ("Rad Tech", "Radiologic Technologist", "Radiology Technician")),
    "Registered Nurse": ("healthcare", ("Registered Nurse", "RN")),
    "Clinical Pharmacist": ("healthcare", ("Clinical Pharmacist",)),
    "Pharmacist": ("healthcare", ("Pharmacist",)),
    "Software Engineer": ("IT", ("Software Engineer", "Software Developer")),
    "Systems Administrator": ("IT", ("Systems Administrator", "System Administrator")),
    "Data Analyst": ("IT", ("Data Analyst",)),
    "Medical Assistant": ("healthcare", ("Medical Assistant",)),
    "Pharmacy Technician": ("healthcare", ("Pharmacy Technician",)),
    "Customer Service Representative": ("non-IT", ("Customer Service Representative",)),
    "Warehouse Associate": ("non-IT", ("Warehouse Associate",)),
    "Administrative Assistant": ("non-IT", ("Administrative Assistant",)),
    "Cashier": ("non-IT", ("Cashier",)),
    "Accountant": ("non-IT", ("Accountant",)),
    "Project Manager": ("non-IT", ("Project Manager",)),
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


def parse_rules(text: str) -> ParsedResume:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    sections = split_sections(lines)
    email = EMAIL.search(text)
    phone = PHONE.search(text)
    header_names = [re.split(r"\s*[|\u2022]\s*|,\s*(?:LVN|RN|LPN|CNA|BSN)\b", line, maxsplit=1,
                             flags=re.IGNORECASE)[0].strip() for line in sections["header"][:4]]
    header_names = [EMAIL.split(PHONE.split(line)[0])[0].strip(" :-") for line in header_names]
    candidate_name = next((line for line in header_names
                           if NAME.fullmatch(line) and 2 <= len(line.split()) <= 4
                           and not any(contains(line, alias)
                                       for _, aliases in TITLES.values() for alias in aliases)
                           and line.lower() not in {"professional summary", "curriculum vitae", "summary of qualifications",
                                                     "contact information", "work experience", "professional experience"}), None)
    location = next((match for line in sections["header"][:10]
                     if (match := CITY_STATE.fullmatch(line))), None)
    patterns = tuple((alias, title) for title, (_, aliases) in TITLES.items() for alias in aliases)
    entity_name, titles = resume_entities(
        "\n".join(sections["header"][:8]), "\n".join(sections.get("employment", [])), patterns
    )
    if candidate_name is None and entity_name is not None and NAME.fullmatch(entity_name):
        candidate_name = entity_name
    if not titles:
        exact_titles = {alias.casefold(): title for alias, title in patterns}
        titles = list(dict.fromkeys(exact_titles[line.casefold()] for line in lines
                                    if line.casefold() in exact_titles))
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
        current_title=titles[0] if titles else None,
        previous_titles=titles[1:],
        profession=TITLES[titles[0]][0] if titles else None,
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
