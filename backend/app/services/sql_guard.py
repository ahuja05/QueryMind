"""Validates SQL before it touches the database.

Parses the query into an AST (sqlglot) instead of using regexes, so tricks like
comments, casing or nested statements can't sneak a write past the check.
Defense in depth: the executor also runs every query in a READ ONLY transaction
with a statement timeout and a search_path locked to the user's schema.
"""
import sqlglot
from sqlglot import exp


class SQLGuardError(Exception):
    pass


_ALLOWED_ROOTS = tuple(
    t for t in (exp.Select, getattr(exp, "Union", None), getattr(exp, "Intersect", None), getattr(exp, "Except", None)) if t
)

_FORBIDDEN_NODES = tuple(
    t
    for t in (
        getattr(exp, name, None)
        for name in (
            "Insert", "Update", "Delete", "Drop", "Create", "Alter", "AlterTable", "Command", "Into",
            "Merge", "TruncateTable", "Copy", "Set", "Pragma", "Transaction", "Commit", "Rollback",
            "Grant", "LoadData", "Lock",
        )
    )
    if t
)

_FORBIDDEN_FUNCS = {
    "pg_sleep", "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file", "lo_import", "lo_export",
    "dblink", "dblink_exec", "pg_terminate_backend", "pg_cancel_backend", "set_config", "current_setting",
    "query_to_xml", "query_to_json", "txid_current", "nextval", "setval",
}
_FORBIDDEN_PREFIXES = ("pg_", "lo_", "dblink")


def _func_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    return node.sql_name().lower()


def validate_sql(sql: str, allowed_tables: set[str], schema: str) -> str:
    """Return the cleaned SQL if it is a single safe SELECT, else raise SQLGuardError."""
    cleaned = (sql or "").strip().rstrip(";").strip()
    if not cleaned:
        raise SQLGuardError("Empty query.")

    try:
        statements = [s for s in sqlglot.parse(cleaned, read="postgres") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise SQLGuardError(f"Could not parse SQL: {str(e).splitlines()[0]}") from e

    if len(statements) != 1:
        raise SQLGuardError("Only a single statement is allowed.")
    stmt = statements[0]

    if not isinstance(stmt, _ALLOWED_ROOTS):
        raise SQLGuardError("Only SELECT queries are allowed.")

    for node in stmt.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise SQLGuardError(f"Statement type not allowed: {type(node).__name__.upper()}.")
        if isinstance(node, exp.Func):
            name = _func_name(node)
            if name in _FORBIDDEN_FUNCS or name.startswith(_FORBIDDEN_PREFIXES):
                raise SQLGuardError(f"Function not allowed: {name}().")

    allowed = {t.lower() for t in allowed_tables}
    cte_names = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
    for table in stmt.find_all(exp.Table):
        if isinstance(table.this, exp.Func):  # table-valued function, e.g. generate_series(...)
            continue
        if table.catalog or (table.db and table.db.lower() != schema.lower()):
            raise SQLGuardError("Queries may only reference your own tables.")
        name = table.name.lower()
        if name not in allowed and name not in cte_names:
            raise SQLGuardError(f"Unknown table: {table.name}. Available: {', '.join(sorted(allowed))}.")

    return cleaned
