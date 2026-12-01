from functools import lru_cache
from os import environ

import spacy
from spacy.language import Language
from spacy.pipeline import EntityRuler


@lru_cache(maxsize=1)
def entity_pipeline(patterns: tuple[tuple[str, str], ...]) -> Language:
    model = environ.get("SPACY_MODEL", "").strip()
    nlp = spacy.load(model) if model else spacy.blank("en")
    ruler = nlp.add_pipe(
        "entity_ruler", config={"phrase_matcher_attr": "LOWER", "overwrite_ents": False}
    )
    assert isinstance(ruler, EntityRuler)
    ruler.add_patterns([{"label": "ATS_TITLE", "pattern": alias, "id": title}
                        for alias, title in patterns])
    return nlp


def resume_entities(
    header: str, employment: str, patterns: tuple[tuple[str, str], ...]
) -> tuple[str | None, list[str]]:
    nlp = entity_pipeline(patterns)
    header_doc, employment_doc = tuple(nlp.pipe((header, employment)))
    name = next((entity.text for entity in header_doc.ents if entity.label_ == "PERSON"), None)
    titles = dict.fromkeys(
        entity.ent_id_ for document in (header_doc, employment_doc) for entity in document.ents
        if entity.label_ == "ATS_TITLE" and entity.ent_id_
    )
    return name, list(titles)
