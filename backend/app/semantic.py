import math
from hashlib import sha256
from typing import Any
from uuid import UUID

from sqlalchemy import Select, select, text
from sqlalchemy.orm import Session

from app.llm import HTTPModelProvider, LLMProvider, LLMUnavailable, cache_key
from app.privacy import external_allowed, external_resume_excerpt
from app.recruitment import Candidate, SourceFile
from app.resume_ai import ModelCache, local_endpoint


def model_key(provider: LLMProvider) -> str:
    endpoint = provider.base_url if isinstance(provider, HTTPModelProvider) else ""
    return sha256(f"{endpoint}|{provider.embedding_model}".encode()).hexdigest()


def vector_literal(vector: list[float]) -> str:
    if not vector or len(vector) > 16000 or not all(math.isfinite(value) for value in vector):
        raise LLMUnavailable("Model returned unsupported vector values")
    return "[" + ",".join(str(value) for value in vector) + "]"


def embedding_input(db: Session, provider: LLMProvider, value: str) -> str:
    if local_endpoint(provider):
        return value
    return external_resume_excerpt(value) if external_allowed(db) else ""


def remove_embeddings(db: Session, source: SourceFile) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("DELETE FROM candidate_embeddings WHERE source_file_id = :id"),
                   {"id": source.id})


def index_embeddings(
    db: Session, provider: LLMProvider, source: SourceFile, candidate: Candidate, value: str
) -> None:
    if db.get_bind().dialect.name != "postgresql":
        return
    remove_embeddings(db, source)
    value = embedding_input(db, provider, value)
    if not value:
        return
    chunks = [value[offset:offset + 1500] for offset in range(0, len(value[:12000]), 1350)]
    model = model_key(provider)
    key = cache_key(source.content_hash or "", "profile-embedding-v1", model, "embed", value)
    saved = db.get(ModelCache, key)
    try:
        vectors = ([vector_literal(vector) for vector in provider.embed(chunks)]
                   if saved is None else saved.value["vectors"])
    except LLMUnavailable:
        return
    if saved is None:
        db.add(ModelCache(key=key, document_hash=source.content_hash or "", value={"vectors": vectors}))
    db.execute(text(
        "INSERT INTO candidate_embeddings (source_file_id, candidate_id, chunk, model, embedding) "
        "VALUES (:source, :candidate, :chunk, :model, CAST(:embedding AS vector))"
    ), [{"source": source.id, "candidate": candidate.id, "chunk": chunk, "model": model,
         "embedding": vector} for chunk, vector in enumerate(vectors)])


def semantic_ids(
    db: Session, provider: LLMProvider, query: str, allowed_ids: Select[Any], limit: int = 200,
) -> list[UUID]:
    if db.get_bind().dialect.name != "postgresql":
        return []
    query = embedding_input(db, provider, query)
    if not query:
        return []
    try:
        embedding = provider.embed([query])[0]
        vector = vector_literal(embedding)
    except (LLMUnavailable, IndexError):
        return []
    # Rank chunks first so candidates with long resumes do not crowd the result set.
    from sqlalchemy import Integer, String, Uuid, column, table

    chunks = table("candidate_embeddings", column("candidate_id", Uuid), column("model", String),
                   column("embedding"), column("chunk", Integer))
    from sqlalchemy import func
    nearest = select(chunks.c.candidate_id).where(
        chunks.c.model == model_key(provider), chunks.c.candidate_id.in_(allowed_ids)
    )
    if len(embedding) == 768:
        nearest = nearest.where(text("vector_dims(embedding) = 768")).order_by(
            text("(embedding::vector(768)) <=> CAST(:vector AS vector(768))")
        )
    else:
        nearest = nearest.where(func.vector_dims(chunks.c.embedding) == len(embedding)).order_by(
            chunks.c.embedding.op("<=>")(text("CAST(:vector AS vector)"))
        )
    nearest = nearest.limit(limit * 4)
    return list(dict.fromkeys(db.scalars(nearest, {"vector": vector})))[:limit]


def reciprocal_rank_fusion(*rankings: list[UUID]) -> list[UUID]:
    scores: dict[UUID, float] = {}
    for ranking in rankings:
        for index, identity in enumerate(ranking, start=1):
            scores[identity] = scores.get(identity, 0.0) + 1 / (60 + index)
    return sorted(scores, key=lambda identity: (-scores[identity], str(identity)))
