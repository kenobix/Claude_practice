"""Bind column names once, then run a tree of physical operators."""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
import operator
from types import MappingProxyType

from .syntax import (
    MAX_INT, MIN_INT, Boolean, Column, Comparison, Literal, NullCheck,
    Predicate, Query, SQLError, Value, check_text, identifier, parse,
)


Row = tuple[Value, ...]
ColumnType = type[int] | type[str]
COMPARE = {
    "=": operator.eq, "!=": operator.ne, "<>": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[tuple[str, ColumnType], ...]
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class BoundColumn:
    position: int
    alias: str
    name: str
    kind: ColumnType

    @property
    def label(self) -> str:
        return f"{self.alias}.{self.name}"


Operand = Literal | BoundColumn


@dataclass(frozen=True)
class BoundComparison:
    left: Operand
    op: str
    right: Operand


@dataclass(frozen=True)
class BoundNullCheck:
    operand: Operand
    negate: bool


@dataclass(frozen=True)
class BoundBoolean:
    op: str
    terms: tuple["BoundPredicate", ...]


BoundPredicate = BoundComparison | BoundNullCheck | BoundBoolean


def resolve(column: Column, scope: tuple[BoundColumn, ...]) -> BoundColumn:
    candidates = [
        field for field in scope
        if column.name == field.name and column.qualifier in (None, field.alias)
    ]
    if len(candidates) != 1:
        reason = "ambiguous" if candidates else "unknown"
        name = f"{column.qualifier}.{column.name}" if column.qualifier else column.name
        raise SQLError(f"{reason} column: {name}")
    return candidates[0]


def operand_type(operand: Operand) -> ColumnType | None:
    if isinstance(operand, BoundColumn):
        return operand.kind
    return type(operand.value) if operand.value is not None else None


def bind(predicate: Predicate, scope: tuple[BoundColumn, ...]) -> BoundPredicate:
    def operand(value: Column | Literal) -> Operand:
        return resolve(value, scope) if isinstance(value, Column) else value

    match predicate:
        case Comparison(left, op, right):
            bound_left, bound_right = operand(left), operand(right)
            types = operand_type(bound_left), operand_type(bound_right)
            if None not in types and types[0] is not types[1]:
                raise SQLError("comparison operands have different types")
            return BoundComparison(bound_left, op, bound_right)
        case NullCheck(value, negate):
            return BoundNullCheck(operand(value), negate)
        case Boolean(op, terms):
            return BoundBoolean(op, tuple(bind(term, scope) for term in terms))


def read(operand: Operand, row: Row) -> Value:
    return row[operand.position] if isinstance(operand, BoundColumn) else operand.value


def evaluate(predicate: BoundPredicate, row: Row) -> bool | None:
    """None represents UNKNOWN. A decisive operand can short-circuit."""
    match predicate:
        case BoundComparison(left, op, right):
            lhs, rhs = read(left, row), read(right, row)
            return None if lhs is None or rhs is None else COMPARE[op](lhs, rhs)
        case BoundNullCheck(operand, negate):
            return (read(operand, row) is None) != negate
        case BoundBoolean(op, terms):
            decisive = op == "or"
            unknown = False
            for term in terms:
                state = evaluate(term, row)
                if state is decisive:
                    return decisive
                unknown |= state is None
            return None if unknown else not decisive


@dataclass(frozen=True)
class TableScan:
    table: Table
    alias: str


@dataclass(frozen=True)
class HashIndex:
    column: str
    buckets: Mapping[Value, tuple[Row, ...]]

    def lookup(self, value: Value) -> tuple[Row, ...]:
        return self.buckets.get(value, ())


@dataclass(frozen=True)
class IndexLookup:
    scan: TableScan
    index: HashIndex
    value: Value


@dataclass(frozen=True)
class EqualityJoin:
    left: TableScan
    right: TableScan
    left_key: BoundColumn
    right_key: BoundColumn
    algorithm: str


@dataclass(frozen=True)
class Filter:
    child: "Operator"
    predicate: BoundPredicate


@dataclass(frozen=True)
class Sort:
    child: "Operator"
    order: tuple[tuple[BoundColumn, bool], ...]


@dataclass(frozen=True)
class Project:
    child: "Operator"
    columns: tuple[BoundColumn, ...]


Operator = TableScan | IndexLookup | EqualityJoin | Filter | Sort | Project


def nested_loop_join(left: tuple[Row, ...], right: tuple[Row, ...],
                     left_key: int, right_key: int) -> Iterator[Row]:
    for lhs in left:
        key = lhs[left_key]
        if key is not None:
            for rhs in right:
                if key == rhs[right_key]:
                    yield lhs + rhs


def hash_join(left: tuple[Row, ...], right: tuple[Row, ...],
              left_key: int, right_key: int) -> Iterator[Row]:
    buckets: dict[Value, list[Row]] = defaultdict(list)
    for rhs in right:
        key = rhs[right_key]
        if key is not None:
            buckets[key].append(rhs)
    for lhs in left:
        for rhs in buckets.get(lhs[left_key], ()):
            yield lhs + rhs


def run(op: Operator) -> Iterator[Row]:
    match op:
        case TableScan(table, _):
            yield from table.rows
        case IndexLookup(_, index, value):
            yield from index.lookup(value)
        case EqualityJoin(left, right, left_key, right_key, algorithm):
            join = hash_join if algorithm == "hash" else nested_loop_join
            yield from join(left.table.rows, right.table.rows, left_key.position,
                            right_key.position - len(left.table.columns))
        case Filter(child, predicate):
            for row in run(child):
                if evaluate(predicate, row) is True:
                    yield row
        case Sort(child, order):
            rows = list(run(child))
            # Stable passes from the least significant key preserve mixed ASC/DESC.
            for column, descending in reversed(order):
                position = column.position
                rows.sort(key=lambda row: (row[position] is not None, row[position]),
                          reverse=descending)
            yield from rows
        case Project(child, columns):
            positions = tuple(column.position for column in columns)
            for row in run(child):
                yield tuple(row[position] for position in positions)


def describe(op: Operator, depth: int = 0) -> Iterator[str]:
    indent = "  " * depth
    match op:
        case TableScan(table, alias):
            yield f"{indent}TableScan {table.name} AS {alias} ({len(table.rows)} rows)"
        case IndexLookup(scan, index, value):
            name = f"{scan.table.name}.{index.column}"
            yield f"{indent}IndexLookup {name} AS {scan.alias} ({scan.alias}.{index.column} = {value!r})"
        case EqualityJoin(left, right, left_key, right_key, algorithm):
            operation = "HashJoin" if algorithm == "hash" else "NestedLoopJoin"
            yield f"{indent}{operation} ON {left_key.label} = {right_key.label}"
            yield from describe(left, depth + 1)
            yield from describe(right, depth + 1)
        case Filter(child, _):
            yield f"{indent}Filter WHERE"
            yield from describe(child, depth + 1)
        case Sort(child, order):
            labels = [f"{column.label} {'DESC' if descending else 'ASC'}"
                      for column, descending in order]
            yield f"{indent}Sort {', '.join(labels)}"
            yield from describe(child, depth + 1)
        case Project(child, columns):
            yield f"{indent}Project {', '.join(column.label for column in columns)}"
            yield from describe(child, depth + 1)


@dataclass(frozen=True)
class Plan:
    root: Project

    def execute(self) -> list[Row]:
        return list(run(self.root))

    def explain(self) -> str:
        return "\n".join(describe(self.root))


def records(value: Iterable, label: str) -> Iterable:
    if isinstance(value, (str, bytes, bytearray, Mapping)) or not isinstance(value, Iterable):
        raise SQLError(f"{label} must be an iterable of tuples or lists")
    return value


def conjunctions(predicate: BoundPredicate) -> Iterator[BoundPredicate]:
    if isinstance(predicate, BoundBoolean) and predicate.op == "and":
        for term in predicate.terms:
            yield from conjunctions(term)
    else:
        yield predicate


class Database:
    def __init__(self) -> None:
        self._tables: dict[str, Table] = {}
        self._indexes: dict[tuple[str, str], HashIndex] = {}

    def add_table(self, name: str, columns: Iterable[tuple[str, ColumnType]],
                  rows: Iterable[Row]) -> None:
        name = identifier(name)
        if name in self._tables:
            raise SQLError(f"table already exists: {name}")
        schema = {}
        for field in records(columns, "columns"):
            if not isinstance(field, (list, tuple)) or len(field) != 2:
                raise SQLError("schema entries must contain a name and type")
            column, kind = field
            column = identifier(column)
            if column in schema or (kind is not int and kind is not str):
                raise SQLError(f"invalid or duplicate column: {column}")
            schema[column] = kind
        if not schema:
            raise SQLError("table requires at least one column")
        snapshot = []
        for row in records(rows, "rows"):
            if not isinstance(row, (tuple, list)) or len(row) != len(schema):
                raise SQLError("row does not match schema width")
            for value, (column, kind) in zip(row, schema.items()):
                if value is None:
                    continue
                if type(value) is not kind:
                    raise SQLError(f"invalid value type for column: {column}")
                if kind is int and not MIN_INT <= value <= MAX_INT:
                    raise SQLError(f"integer out of range for column: {column}")
                if kind is str:
                    check_text(value)
            snapshot.append(tuple(row))
        self._tables[name] = Table(name, tuple(schema.items()), tuple(snapshot))

    def table(self, name: str) -> Table:
        name = identifier(name)
        try:
            return self._tables[name]
        except KeyError:
            raise SQLError(f"unknown table: {name}") from None

    def create_index(self, table: str, column: str) -> None:
        source = self.table(table)
        column = identifier(column)
        field = resolve(Column(None, column), self.fields(source, source.name))
        name = (source.name, column)
        if name in self._indexes:
            raise SQLError(f"index already exists: {source.name}.{column}")
        buckets: dict[Value, list[Row]] = defaultdict(list)
        for row in source.rows:
            value = row[field.position]
            if value is not None:
                buckets[value].append(row)
        frozen = {value: tuple(rows) for value, rows in buckets.items()}
        self._indexes[name] = HashIndex(column, MappingProxyType(frozen))

    def choose_access(self, scan: TableScan, predicate: BoundPredicate) -> TableScan | IndexLookup:
        for term in conjunctions(predicate):
            if not isinstance(term, BoundComparison) or term.op != "=":
                continue
            field, value = term.left, term.right
            if isinstance(field, Literal):
                field, value = value, field
            if isinstance(field, BoundColumn) and isinstance(value, Literal) and value.value is not None:
                index = self._indexes.get((scan.table.name, field.name))
                if index is not None:
                    return IndexLookup(scan, index, value.value)
        return scan

    @staticmethod
    def fields(table: Table, alias: str, offset: int = 0) -> tuple[BoundColumn, ...]:
        return tuple(BoundColumn(index, alias, name, kind)
                     for index, (name, kind) in enumerate(table.columns, offset))

    def plan(self, query: Query, *, join: str = "auto", access: str = "auto") -> Plan:
        if join not in ("auto", "nested", "hash"):
            raise SQLError("join strategy must be auto, nested, or hash")
        if access not in ("auto", "scan"):
            raise SQLError("access strategy must be auto or scan")
        table = self.table(query.source.table)
        scope = self.fields(table, query.source.alias)
        left = TableScan(table, query.source.alias)
        source: Operator = left
        if query.join is not None:
            clause = query.join
            right = TableScan(self.table(clause.source.table), clause.source.alias)
            if left.alias == right.alias:
                raise SQLError(f"duplicate table alias: {left.alias}")
            scope += self.fields(right.table, right.alias, len(scope))
            lhs, rhs = resolve(clause.left, scope), resolve(clause.right, scope)
            if lhs.alias == rhs.alias or lhs.kind is not rhs.kind:
                raise SQLError("JOIN needs same-typed columns from opposite inputs")
            if lhs.alias != left.alias:
                lhs, rhs = rhs, lhs
            algorithm = join
            if join == "auto":
                algorithm = "nested" if len(table.rows) * len(right.table.rows) <= 64 else "hash"
            source = EqualityJoin(left, right, lhs, rhs, algorithm)
        if query.where is not None:
            predicate = bind(query.where, scope)
            if query.join is None and access == "auto":
                source = self.choose_access(left, predicate)
            source = Filter(source, predicate)
        if query.order:
            order = tuple((resolve(item.column, scope), item.descending) for item in query.order)
            source = Sort(source, order)
        columns = scope if query.columns is None else tuple(resolve(col, scope) for col in query.columns)
        return Plan(Project(source, columns))

    def prepare(self, sql: str, *, join: str = "auto", access: str = "auto") -> Plan:
        return self.plan(parse(sql), join=join, access=access)

    def run(self, sql: str, *, join: str = "auto", access: str = "auto") -> list[Row] | str:
        query = parse(sql)
        plan = self.plan(query, join=join, access=access)
        return plan.explain() if query.explain else plan.execute()
