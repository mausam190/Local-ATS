"""Measure the indexed Boolean example on an empty synthetic PostgreSQL database."""

import argparse
from statistics import quantiles
from time import perf_counter

from app.boolean_search import compile_sql, parse
from app.recruitment import Candidate
from app.settings import database_url
from sqlalchemy import create_engine, func, literal_column, select, text

PRD_QUERY = '("Pharmacist" OR "Clinical Pharmacist") AND ("Inpatient" OR "Acute Care") AND "Epic"'


def benchmark(count: int, repetitions: int) -> None:
    url = database_url()
    if not url:
        raise SystemExit("Set DATABASE_URL to an isolated migrated PostgreSQL database")
    engine = create_engine(url)
    if engine.dialect.name != "postgresql":
        raise SystemExit("The benchmark requires PostgreSQL")
    with engine.begin() as connection:
        if connection.scalar(select(func.count()).select_from(Candidate)):
            raise SystemExit("Benchmark requires a database with no candidate records")
        connection.execute(text(
            "INSERT INTO candidates (id, name, profession, state, search_text, profile, corrections) "
            "SELECT gen_random_uuid(), 'Synthetic Applicant ' || n, "
            "CASE WHEN n % 97 = 0 THEN 'healthcare' ELSE 'IT' END, "
            "CASE WHEN n % 97 = 0 THEN 'OK' ELSE 'TX' END, "
            "CASE WHEN n % 97 = 0 THEN 'Clinical Pharmacist Inpatient Acute Care Epic' "
            "ELSE 'Software Engineer Python Docker Linux' END, '{}'::json, '{}'::json "
            "FROM generate_series(1, :count) AS n"
        ), {"count": count})
        connection.execute(text("ANALYZE candidates"))
    full_text = Candidate.search_text.__clause_element__()
    vector = func.to_tsvector(literal_column("'simple'::regconfig"), full_text)
    query = (select(Candidate.id)
             .where(compile_sql(parse(PRD_QUERY), vector, full_text, postgres=True)).limit(25))
    with engine.connect() as connection:
        for _ in range(5):
            connection.execute(query).all()
        values = []
        for _ in range(repetitions):
            start = perf_counter()
            rows = connection.execute(query).all()
            values.append((perf_counter() - start) * 1000)
        if not rows:
            raise SystemExit("Expected representative matches")
    p95 = quantiles(values, n=100, method="inclusive")[94]
    print(f"{count:,} candidates, {repetitions} queries: p95 {p95:.1f} ms")
    engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=20000)
    parser.add_argument("--repetitions", type=int, default=40)
    args = parser.parse_args()
    if args.count < 97 or args.repetitions < 2:
        parser.error("Provide at least 97 candidates and two repetitions")
    benchmark(args.count, args.repetitions)
