import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user, owned_dataset
from app.core.db import get_db
from app.models import Dataset, QueryLog, User
from app.services import llm
from app.services.charts import choose_chart
from app.services.executor import QueryExecutionError, run_query
from app.services.nl2sql import TableContext, answer_question, summarize_answer
from app.services.profiler import sample_rows
from app.services.sql_guard import SQLGuardError, validate_sql

router = APIRouter(prefix="/api", tags=["query"])


class AskBody(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class SqlBody(BaseModel):
    sql: str = Field(min_length=1, max_length=20000)


class FeedbackBody(BaseModel):
    value: int = Field(ge=-1, le=1)


def _log_out(q: QueryLog) -> dict:
    return {
        "id": q.id,
        "source": q.source,
        "question": q.question,
        "sql": q.sql,
        "explanation": q.explanation,
        "answer": q.answer,
        "status": q.status,
        "error": q.error,
        "attempts": q.attempts,
        "row_count": q.row_count,
        "latency_ms": q.latency_ms,
        "chart": q.chart,
        "feedback": q.feedback,
        "created_at": q.created_at,
    }


def _response(q: QueryLog, result: dict | None) -> dict:
    return {
        **_log_out(q),
        "columns": result["columns"] if result else [],
        "rows": result["rows"] if result else [],
        "truncated": result["truncated"] if result else False,
    }


@router.post("/datasets/{dataset_id}/ask")
def ask(body: AskBody, ds: Dataset = Depends(owned_dataset), user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not llm.is_configured():
        raise HTTPException(400, f"No LLM configured. Add an API key for '{llm.provider()}' in backend/.env.")
    start = time.perf_counter()

    history = db.execute(
        select(QueryLog.question, QueryLog.sql)
        .where(QueryLog.dataset_id == ds.id, QueryLog.source == "nl", QueryLog.status == "success")
        .order_by(QueryLog.created_at.desc())
        .limit(3)
    ).all()
    ctx = TableContext(
        schema=ds.schema_name, table=ds.table_name, columns=ds.columns, profile=ds.profile,
        samples=sample_rows(ds.schema_name, ds.table_name),
    )
    try:
        out = answer_question(ctx, body.question.strip(), [(h.question, h.sql) for h in reversed(history)])
    except llm.LLMError as e:
        raise HTTPException(502, str(e)) from e

    answer = summarize_answer(body.question, out.sql, out.result) if out.status == "success" else None
    chart = choose_chart(out.result["columns"], out.result["rows"]) if out.result else None
    log = QueryLog(
        user_id=user.id, dataset_id=ds.id, source="nl", question=body.question.strip(), sql=out.sql or None,
        explanation=out.explanation, answer=answer, status=out.status, error=out.error, attempts=out.attempts,
        row_count=out.result["row_count"] if out.result else 0,
        latency_ms=int((time.perf_counter() - start) * 1000), chart=chart,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return _response(log, out.result)


@router.post("/datasets/{dataset_id}/sql")
def run_sql(body: SqlBody, ds: Dataset = Depends(owned_dataset), user: User = Depends(current_user), db: Session = Depends(get_db)):
    start = time.perf_counter()
    result, error, status = None, None, "success"
    sql = body.sql.strip()
    try:
        sql = validate_sql(sql, {ds.table_name}, ds.schema_name)
        result = run_query(ds.schema_name, sql)
    except SQLGuardError as e:
        error, status = str(e), "rejected"
    except QueryExecutionError as e:
        error, status = str(e), "error"

    log = QueryLog(
        user_id=user.id, dataset_id=ds.id, source="sql", sql=sql, status=status, error=error,
        row_count=result["row_count"] if result else 0, latency_ms=int((time.perf_counter() - start) * 1000),
        chart=choose_chart(result["columns"], result["rows"]) if result else None,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return _response(log, result)


@router.get("/datasets/{dataset_id}/history")
def history(ds: Dataset = Depends(owned_dataset), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(QueryLog).where(QueryLog.dataset_id == ds.id).order_by(QueryLog.created_at.desc()).limit(100)
    )
    return [_log_out(q) for q in rows]


@router.post("/queries/{query_id}/feedback")
def feedback(query_id: int, body: FeedbackBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = db.get(QueryLog, query_id)
    if not q or q.user_id != user.id:
        raise HTTPException(404, "Query not found.")
    q.feedback = body.value
    db.commit()
    return {"ok": True}


@router.get("/stats")
def stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Usage analytics about the app itself, computed with SQL aggregates."""
    row = db.execute(
        select(
            func.count(QueryLog.id),
            func.count(QueryLog.id).filter(QueryLog.source == "nl"),
            func.avg(case((QueryLog.status == "success", 1.0), else_=0.0)).filter(QueryLog.source == "nl"),
            func.avg(QueryLog.attempts).filter(QueryLog.source == "nl"),
            func.avg(QueryLog.latency_ms).filter(QueryLog.source == "nl"),
            func.count(QueryLog.id).filter(QueryLog.feedback == 1),
            func.count(QueryLog.id).filter(QueryLog.feedback == -1),
        ).where(QueryLog.user_id == user.id)
    ).one()
    return {
        "total_queries": row[0],
        "nl_queries": row[1],
        "nl_success_rate": round(float(row[2]) * 100, 1) if row[2] is not None else None,
        "avg_attempts": round(float(row[3]), 2) if row[3] is not None else None,
        "avg_latency_ms": int(row[4]) if row[4] is not None else None,
        "thumbs_up": row[5],
        "thumbs_down": row[6],
    }
