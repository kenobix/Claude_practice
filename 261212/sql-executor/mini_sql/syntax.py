"""Tokenize and parse the supported SQL subset into an immutable AST."""

from dataclasses import dataclass
import re


class SQLError(ValueError):
    """SQL or catalog input is outside the supported subset."""


Value = int | str | None
MIN_INT, MAX_INT = -(2**63), 2**63 - 1
KEYWORDS = frozenset("""
    SELECT FROM AS INNER JOIN ON WHERE AND OR ORDER BY ASC DESC
    EXPLAIN IS NOT NULL
""".lower().split())
NAME = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")
LEXEME = re.compile(
    r"(?P<space>[ \t\r\n\f]+)|(?P<string>'(?:''|[^'])*')|"
    r"(?P<integer>[0-9]+(?![a-zA-Z_0-9]))|(?P<name>[a-zA-Z_][a-zA-Z_0-9]*)|"
    r"(?P<symbol><=|>=|<>|!=|[=<>.,*();+-])"
)
COMPARISONS = frozenset(("=", "<>", "!=", "<", "<=", ">", ">="))


def identifier(value: str) -> str:
    if type(value) is not str or not NAME.fullmatch(value) or value.lower() in KEYWORDS:
        raise SQLError(f"invalid identifier: {value!r}")
    return value.lower()


def check_text(value: str) -> None:
    if "\0" in value:
        raise SQLError("NUL is not supported")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise SQLError("text must be UTF-8 encodable") from error


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    position: int


def tokenize(sql: str) -> tuple[Token, ...]:
    if type(sql) is not str or len(sql) > 16_384:
        raise SQLError("SQL must be a string of at most 16,384 characters")
    check_text(sql)
    tokens = []
    position = 0
    while position < len(sql):
        match = LEXEME.match(sql, position)
        if match is None:
            raise SQLError(f"unexpected character at {position}: {sql[position]!r}")
        kind, text = match.lastgroup, match[0]
        if kind == "name":
            text = text.lower()
            if text in KEYWORDS:
                kind = text
        elif kind == "symbol":
            kind = text
        if kind != "space":
            tokens.append(Token(kind, text, position))
            if len(tokens) > 1_024:
                raise SQLError("SQL has more than 1,024 tokens")
        position = match.end()
    return (*tokens, Token("eof", "", position))


@dataclass(frozen=True)
class Column:
    qualifier: str | None
    name: str


@dataclass(frozen=True)
class Literal:
    value: Value


@dataclass(frozen=True)
class Comparison:
    left: Column | Literal
    op: str
    right: Column | Literal


@dataclass(frozen=True)
class NullCheck:
    operand: Column | Literal
    negate: bool


@dataclass(frozen=True)
class Boolean:
    op: str
    terms: tuple["Predicate", ...]


Predicate = Comparison | NullCheck | Boolean


@dataclass(frozen=True)
class Source:
    table: str
    alias: str


@dataclass(frozen=True)
class Join:
    source: Source
    left: Column
    right: Column


@dataclass(frozen=True)
class Ordering:
    column: Column
    descending: bool


@dataclass(frozen=True)
class Query:
    explain: bool
    columns: tuple[Column, ...] | None
    source: Source
    join: Join | None
    where: Predicate | None
    order: tuple[Ordering, ...]


class Parser:
    def __init__(self, tokens: tuple[Token, ...]) -> None:
        self.tokens = tokens
        self.index = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.index]

    def take(self, kind: str) -> Token | None:
        token = self.current
        if token.kind != kind:
            return None
        self.index += 1
        return token

    def expect(self, kind: str) -> Token:
        token = self.take(kind)
        if token is None:
            raise SQLError(f"expected {kind} at {self.current.position}, got {self.current.kind}")
        return token

    def column(self) -> Column:
        name = self.expect("name").text
        if self.take("."):
            return Column(name, self.expect("name").text)
        return Column(None, name)

    def source(self) -> Source:
        table = self.expect("name").text
        alias = self.expect("name").text if self.take("as") else table
        return Source(table, alias)

    def operand(self) -> Column | Literal:
        if self.take("null"):
            return Literal(None)
        if token := self.take("string"):
            return Literal(token.text[1:-1].replace("''", "'"))
        sign = self.take("-") or self.take("+")
        if sign is not None or self.current.kind == "integer":
            token = self.expect("integer")
            digits = token.text.lstrip("0") or "0"
            if len(digits) > 19:
                raise SQLError(f"integer out of range at {token.position}")
            value = int(digits)
            if sign is not None and sign.kind == "-":
                value = -value
            if not MIN_INT <= value <= MAX_INT:
                raise SQLError(f"integer out of range at {token.position}")
            return Literal(value)
        return self.column()

    def condition(self, depth: int) -> Predicate:
        if self.take("("):
            if depth == 32:
                raise SQLError("condition nesting exceeds 32")
            predicate = self.disjunction(depth + 1)
            self.expect(")")
            return predicate
        left = self.operand()
        if self.take("is"):
            negate = self.take("not") is not None
            self.expect("null")
            return NullCheck(left, negate)
        op = self.current.kind
        if op not in COMPARISONS:
            raise SQLError(f"expected a comparison at {self.current.position}")
        self.expect(op)
        return Comparison(left, op, self.operand())

    def conjunction(self, depth: int) -> Predicate:
        terms = [self.condition(depth)]
        while self.take("and"):
            terms.append(self.condition(depth))
        return terms[0] if len(terms) == 1 else Boolean("and", tuple(terms))

    def disjunction(self, depth: int) -> Predicate:
        terms = [self.conjunction(depth)]
        while self.take("or"):
            terms.append(self.conjunction(depth))
        return terms[0] if len(terms) == 1 else Boolean("or", tuple(terms))

    def ordering(self) -> Ordering:
        column = self.column()
        if self.take("desc"):
            return Ordering(column, True)
        self.take("asc")
        return Ordering(column, False)

    def comma_list(self, read):
        values = [read()]
        while self.take(","):
            values.append(read())
        return tuple(values)

    def query(self) -> Query:
        explain = self.take("explain") is not None
        self.expect("select")
        columns = None if self.take("*") else self.comma_list(self.column)
        self.expect("from")
        source = self.source()
        join = None
        if self.take("inner"):
            self.expect("join")
            right_source = self.source()
            self.expect("on")
            left_key = self.column()
            self.expect("=")
            join = Join(right_source, left_key, self.column())
        where = self.disjunction(0) if self.take("where") else None
        order = ()
        if self.take("order"):
            self.expect("by")
            order = self.comma_list(self.ordering)
        self.take(";")
        self.expect("eof")
        return Query(explain, columns, source, join, where, order)


def parse(sql: str) -> Query:
    return Parser(tokenize(sql)).query()
