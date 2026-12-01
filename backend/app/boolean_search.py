import re
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import ColumnElement, and_, func, literal_column, not_, or_

OPERATORS = {"AND", "OR", "NOT"}
TOKEN = re.compile(r'\s+|[()]|"[^"]*"|[^\s()"]+')
MAX_LENGTH = 1024
MAX_TOKENS = 128


class QuerySyntaxError(ValueError):
    """A recruiter-facing search syntax error."""


@dataclass(frozen=True)
class Term:
    value: str
    phrase: bool = False


@dataclass(frozen=True)
class Negation:
    operand: "Node"


@dataclass(frozen=True)
class Compound:
    operator: Literal["AND", "OR"]
    left: "Node"
    right: "Node"


Node = Term | Negation | Compound


class Parser:
    def __init__(self, query: str):
        if len(query) > MAX_LENGTH:
            raise QuerySyntaxError("Search exceeds 1,024 characters.")
        self.tokens: list[str] = []
        offset = 0
        while offset < len(query):
            match = TOKEN.match(query, offset)
            if match is None:
                raise QuerySyntaxError(f'Close the quotation mark at character {offset + 1}.')
            token = match[0]
            if not token.isspace():
                self.tokens.append(token.upper() if token.upper() in OPERATORS else token)
            offset = match.end()
        if len(self.tokens) > MAX_TOKENS:
            raise QuerySyntaxError("Search contains too many terms.")
        self.index = 0

    def peek(self) -> str | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def take(self) -> str | None:
        token = self.peek()
        if token is not None:
            self.index += 1
        return token

    def expression(self) -> Node:
        result = self.and_expression()
        while self.peek() == "OR":
            self.take()
            result = Compound("OR", result, self.and_expression())
        return result

    def and_expression(self) -> Node:
        result = self.atom()
        while self.peek() not in {None, "OR", ")"}:
            if self.peek() == "AND":
                self.take()
            result = Compound("AND", result, self.atom())
        return result

    def atom(self) -> Node:
        token = self.take()
        if token == "NOT":
            return Negation(self.atom())
        if token == "(":
            result = self.expression()
            if self.take() != ")":
                raise QuerySyntaxError("Close the opening parenthesis.")
            return result
        if token in {None, "AND", "OR", ")"}:
            raise QuerySyntaxError("Enter a term, quoted phrase, or parenthesized expression.")
        assert token is not None
        if token.startswith('"'):
            phrase = token[1:-1].strip()
            if not phrase:
                raise QuerySyntaxError("Enter text inside the quotation marks.")
            return Term(phrase, True)
        return Term(token)


def parse(query: str) -> Node:
    parser = Parser(query)
    result = parser.expression()
    if parser.peek() is not None:
        raise QuerySyntaxError("Remove the unmatched closing parenthesis.")
    return result


def compile_sql(
    node: Node, vector: ColumnElement[str], text: ColumnElement[str], *, postgres: bool
) -> ColumnElement[bool]:
    if isinstance(node, Negation):
        return not_(compile_sql(node.operand, vector, text, postgres=postgres))
    if isinstance(node, Compound):
        left = compile_sql(node.left, vector, text, postgres=postgres)
        right = compile_sql(node.right, vector, text, postgres=postgres)
        return and_(left, right) if node.operator == "AND" else or_(left, right)
    substring = func.lower(text).contains(node.value.lower(), autoescape=True)
    if not postgres:
        return substring
    config: ColumnElement[str] = literal_column("'simple'::regconfig")
    function = func.phraseto_tsquery if node.phrase else func.plainto_tsquery
    indexed = vector.bool_op("@@")(function(config, node.value))
    return and_(indexed, substring) if node.phrase else indexed
