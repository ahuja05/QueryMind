"""Natural language -> SQL with schema grounding and an error-driven self-correction loop."""
import json
from dataclasses import dataclass, field

from app.core.config import settings
from app.services import llm
from app.services.executor import QueryExecutionError, run_query
from app.services.ingestion import SQL_TYPES
from app.services.sql_guard import SQLGuardError, validate_sql

SYSTEM_PROMPT = """You are an expert PostgreSQL data analyst. Convert the user's question into ONE read-only PostgreSQL query.

Rules:
- A single SELECT statement (CTEs and window functions are fine). Never modify data.
- Use only the table and columns described. Reference the table without a schema prefix.
- For averages, ratios and percentages use ROUND(CAST(expr AS NUMERIC), 2).
- Give every computed column a short, readable snake_case alias.
- For lists of records, add LIMIT 100 unless the user asks for a specific number.
- "How many ..." questions return a single count, not the matching rows.
- "Which X has the most/highest/lowest ..." questions return only the winning row (ORDER BY ... LIMIT 1).
- When matching text values, use the exact values shown in the column notes; use ILIKE for partial matches.
- For time series, group by DATE_TRUNC(...) and order by the period ascending.
- Prefer answers that are directly chartable: a label column followed by numeric columns.

Respond with JSON only, in this shape:
{"sql": "<the query>", "explanation": "<one sentence describing what the query computes>"}
If the question cannot be answered from this table, respond:
{"sql": "", "explanation": "<why it cannot be answered>"}"""


@dataclass
class TableContext:
    schema: str
    table: str
    columns: list[dict]
    profile: dict | None = None
    samples: dict | None = None  # result of a SELECT * LIMIT 3


@dataclass
class NLResult:
    status: str  # success | error | unanswerable
    sql: str = ""
    explanation: str = ""
    result: dict | None = None
    error: str | None = None
    attempts: int = 0
    trace: list = field(default_factory=list)


def describe_table(ctx: TableContext) -> str:
    prof = {c["name"]: c for c in (ctx.profile or {}).get("columns", [])}
    lines = []
    for c in ctx.columns:
        p = prof.get(c["name"], {})
        notes = []
        if c["original"] != c["name"]:
            notes.append(f'originally "{c["original"]}"')
        if p.get("top_values") and p.get("distinct", 99) <= 30:
            vals = ", ".join(repr(v["value"]) for v in p["top_values"])
            notes.append(f"{p['distinct']} distinct values, most common: {vals}")
        elif p.get("min") is not None and p.get("max") is not None:
            notes.append(f"range {p['min']} to {p['max']}")
        if p.get("null_pct"):
            notes.append(f"{p['null_pct']}% null")
        comment = f"  -- {'; '.join(notes)}" if notes else ""
        lines.append(f"  {c['name']} {SQL_TYPES[c['type']]}{comment}")
    ddl = f"CREATE TABLE {ctx.table} (\n" + ",\n".join(lines) + "\n);"
    rows = (ctx.profile or {}).get("row_count")
    out = ddl + (f"\n-- {rows:,} rows" if rows else "")
    if ctx.samples and ctx.samples.get("rows"):
        out += "\n\nSample rows:\n" + "\n".join(
            json.dumps(dict(zip(ctx.samples["columns"], r)), default=str) for r in ctx.samples["rows"]
        )
    return out


def build_prompt(ctx: TableContext, question: str, history: list[tuple[str, str]], feedback: str | None) -> str:
    parts = [describe_table(ctx)]
    if history:
        parts.append(
            "Earlier questions in this conversation (for follow-ups like 'now only for X'):\n"
            + "\n".join(f"Q: {q}\nSQL: {s}" for q, s in history)
        )
    parts.append(f"Question: {question}")
    if feedback:
        parts.append(feedback)
    return "\n\n".join(parts)


def answer_question(
    ctx: TableContext,
    question: str,
    history: list[tuple[str, str]] | None = None,
    max_attempts: int | None = None,
) -> NLResult:
    """Generate SQL, validate it, run it; on failure feed the error back and retry."""
    max_attempts = max_attempts or settings.MAX_SQL_ATTEMPTS
    out = NLResult(status="error")
    feedback = None
    for attempt in range(1, max_attempts + 1):
        out.attempts = attempt
        data = llm.complete_json(SYSTEM_PROMPT, build_prompt(ctx, question, history or [], feedback))
        sql = str(data.get("sql") or "").strip()
        out.explanation = str(data.get("explanation") or "").strip()
        out.sql = sql
        if not sql:
            out.status = "unanswerable"
            out.error = out.explanation or "The question can't be answered from this data."
            return out
        try:
            clean = validate_sql(sql, {ctx.table}, ctx.schema)
            out.result = run_query(ctx.schema, clean)
            out.sql = clean
            out.status, out.error = "success", None
            out.trace.append({"attempt": attempt, "sql": clean, "error": None})
            return out
        except (SQLGuardError, QueryExecutionError) as e:
            out.error = str(e)
            out.trace.append({"attempt": attempt, "sql": sql, "error": str(e)})
            feedback = (
                f"Your previous attempt:\n{sql}\nfailed with this error:\n{e}\n"
                "Fix the query and respond with the corrected JSON."
            )
    return out


def summarize_answer(question: str, sql: str, result: dict) -> str | None:
    """One or two sentences answering the question from the actual result rows."""
    if not result or not result.get("rows"):
        return None
    preview = [dict(zip(result["columns"], r)) for r in result["rows"][:25]]
    prompt = (
        f"Question: {question}\n\nSQL used:\n{sql}\n\n"
        f"Result ({result['row_count']} rows{', truncated' if result.get('truncated') else ''}; first rows shown):\n"
        f"{json.dumps(preview, default=str)}\n\n"
        "Answer the question in 1-2 plain sentences using these numbers. Do not invent values. "
        "Do not add currency symbols or units unless they appear in the question, column names or data. "
        "Round large numbers sensibly (e.g. 6.52M). No markdown."
    )
    try:
        return llm.complete("You are a concise data analyst.", prompt, effort="low").strip()
    except llm.LLMError:
        return None
