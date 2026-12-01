import pytest
from sqlalchemy import column
from sqlalchemy.dialects import postgresql

from app.boolean_search import (
    Compound,
    Negation,
    Node,
    QuerySyntaxError,
    Term,
    compile_sql,
    parse,
)


@pytest.mark.parametrize(("query", "expected"), [
    ("alpha", Term("alpha")),
    (" ALPHA ", Term("ALPHA")),
    ('"acute care"', Term("acute care", True)),
    ('"AND"', Term("AND", True)),
    ('"a (b)"', Term("a (b)", True)),
    ('" Epic "', Term("Epic", True)),
    ("alpha beta", Compound("AND", Term("alpha"), Term("beta"))),
    ("alpha AND beta", Compound("AND", Term("alpha"), Term("beta"))),
    ("alpha aNd beta", Compound("AND", Term("alpha"), Term("beta"))),
    ("alpha OR beta", Compound("OR", Term("alpha"), Term("beta"))),
    ("alpha oR beta", Compound("OR", Term("alpha"), Term("beta"))),
    ("NOT alpha", Negation(Term("alpha"))),
    ("not alpha", Negation(Term("alpha"))),
    ("NOT NOT alpha", Negation(Negation(Term("alpha")))),
    ("(alpha)", Term("alpha")),
    ("((alpha))", Term("alpha")),
    ("( alpha )", Term("alpha")),
    ("(alpha)(beta)", Compound("AND", Term("alpha"), Term("beta"))),
    ("alpha(beta)", Compound("AND", Term("alpha"), Term("beta"))),
    ('alpha"beta gamma"', Compound("AND", Term("alpha"), Term("beta gamma", True))),
    ("alpha NOT beta", Compound("AND", Term("alpha"), Negation(Term("beta")))),
    ("alpha AND NOT beta", Compound("AND", Term("alpha"), Negation(Term("beta")))),
    ("alpha OR NOT beta", Compound("OR", Term("alpha"), Negation(Term("beta")))),
    ("NOT(alpha OR beta)", Negation(Compound("OR", Term("alpha"), Term("beta")))),
    ("alpha\nbeta", Compound("AND", Term("alpha"), Term("beta"))),
    ("alpha\tbeta", Compound("AND", Term("alpha"), Term("beta"))),
    ("ANDY", Term("ANDY")),
    ("ORACLE", Term("ORACLE")),
    ("NOTABLE", Term("NOTABLE")),
    ("CompTIA Security+", Compound("AND", Term("CompTIA"), Term("Security+"))),
    ("patient-care", Term("patient-care")),
    ("(alpha OR beta) AND gamma", Compound(
        "AND", Compound("OR", Term("alpha"), Term("beta")), Term("gamma")
    )),
    ("alpha OR beta AND gamma", Compound(
        "OR", Term("alpha"), Compound("AND", Term("beta"), Term("gamma"))
    )),
    ("alpha AND beta OR gamma", Compound(
        "OR", Compound("AND", Term("alpha"), Term("beta")), Term("gamma")
    )),
])
def test_parse(query: str, expected: Node) -> None:
    assert parse(query) == expected


@pytest.mark.parametrize("query", [
    "", "   ", '""', '"   "', '"alpha', 'alpha "', "AND alpha", "OR alpha", "alpha AND",
    "alpha OR", "alpha NOT", "NOT", "NOT OR beta", "(alpha", "alpha)", "(alpha))", "()",
    "alpha AND OR beta", "alpha OR AND beta", "(alpha OR)", "a" * 1025, "a " * 129,
])
def test_invalid_query_messages(query: str) -> None:
    with pytest.raises(QuerySyntaxError, match=r".+\.$"):
        parse(query)


def test_prd_example_compiles_as_indexed_parameterized_postgres_search() -> None:
    query = '("Pharmacist" OR "Clinical Pharmacist") AND ("Inpatient" OR "Acute Care") AND "Epic"'
    compiled = compile_sql(parse(query), column("resume_vector"), column("resume_text"),
                           postgres=True).compile(dialect=postgresql.dialect())
    assert str(compiled).count("phraseto_tsquery(") == 5
    assert "Pharmacist" not in str(compiled)
    assert {"Pharmacist", "Clinical Pharmacist", "Inpatient", "Acute Care", "Epic"} <= set(
        compiled.params.values()
    )
