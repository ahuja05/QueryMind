"""Runs SELECT queries inside a locked-down, read-only transaction."""
import math
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from datetime import time as dtime
from decimal import Decimal

import psycopg

from app.core.config import settings
from app.core.db import engine


class QueryExecutionError(Exception):
    pass


def to_jsonable(v):
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else v
    if isinstance(v, Decimal):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(v, (datetime, date, dtime)):
        return v.isoformat()
    if isinstance(v, timedelta):
        return str(v)
    if isinstance(v, (list, tuple)):
        return [to_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(k): to_jsonable(x) for k, x in v.items()}
    return str(v)


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _error_message(e: psycopg.Error, timeout_ms: int) -> str:
    diag = getattr(e, "diag", None)
    msg = diag.message_primary if diag is not None and diag.message_primary else str(e)
    if "statement timeout" in msg:
        msg = f"Query took longer than {timeout_ms / 1000:.0f}s and was cancelled."
    return msg


class ReadOnlySession:
    """Several queries over one connection and one READ ONLY transaction.

    Every query inherits: READ ONLY, a statement timeout, and search_path = the user's
    schema. Batching queries this way matters with a remote database: a fresh connection
    per query costs several network round trips. SET LOCAL is used (not session-level SET)
    so nothing leaks through Neon's transaction-mode connection pooler.
    """

    def __init__(self, pg: psycopg.Connection, schema: str, timeout_ms: int):
        self.pg, self.schema, self.timeout_ms = pg, schema, timeout_ms
        self._begin()

    def _begin(self):
        with self.pg.cursor() as cur:
            cur.execute(
                "SET TRANSACTION READ ONLY; "
                f"SET LOCAL statement_timeout = {int(self.timeout_ms)}; "
                f"SET LOCAL search_path TO {quote_ident(self.schema)}"
            )

    def query(self, sql: str, max_rows: int | None = None) -> dict:
        max_rows = max_rows or settings.MAX_RESULT_ROWS
        start = time.perf_counter()
        try:
            with self.pg.cursor() as cur:
                cur.execute(sql)
                if cur.description is None:
                    columns, rows = [], []
                else:
                    columns = [d.name for d in cur.description]
                    rows = cur.fetchmany(max_rows + 1)
        except psycopg.Error as e:
            # A failed statement aborts the transaction; start a fresh one so the session stays usable.
            self.pg.rollback()
            self._begin()
            raise QueryExecutionError(_error_message(e, self.timeout_ms)) from e

        truncated = len(rows) > max_rows
        rows = rows[:max_rows]
        return {
            "columns": columns,
            "rows": [[to_jsonable(v) for v in row] for row in rows],
            "row_count": len(rows),
            "truncated": truncated,
            "elapsed_ms": int((time.perf_counter() - start) * 1000),
        }

    def records(self, sql: str, max_rows: int | None = None) -> list[dict]:
        res = self.query(sql, max_rows=max_rows)
        return [dict(zip(res["columns"], r)) for r in res["rows"]]

    def one(self, sql: str) -> dict:
        res = self.query(sql, max_rows=1)
        return dict(zip(res["columns"], res["rows"][0])) if res["rows"] else {}


@contextmanager
def readonly_session(schema: str, timeout_ms: int | None = None):
    timeout = int(timeout_ms or settings.QUERY_TIMEOUT_MS)
    raw = engine.raw_connection()
    try:
        pg = raw.driver_connection
        try:
            session = ReadOnlySession(pg, schema, timeout)
        except psycopg.Error as e:
            raise QueryExecutionError(_error_message(e, timeout)) from e
        yield session
        pg.rollback()  # read-only: nothing to commit
    finally:
        raw.close()


def run_query(schema: str, sql: str, max_rows: int | None = None, timeout_ms: int | None = None) -> dict:
    """Execute one SELECT with: READ ONLY transaction, statement timeout, search_path = user schema."""
    with readonly_session(schema, timeout_ms) as s:
        return s.query(sql, max_rows=max_rows)
