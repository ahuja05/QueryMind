import logging
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user, owned_dataset
from app.core.config import settings
from app.core.db import get_db
from app.models import Dataset, User
from app.services.executor import QueryExecutionError, quote_ident, readonly_session, run_query
from app.services.ingestion import IngestionError, drop_table, ingest
from app.services.insights import generate_insights, summarize_insights
from app.services.profiler import build_profile

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/datasets", tags=["datasets"])


def dataset_summary(ds: Dataset) -> dict:
    return {
        "id": ds.id,
        "name": ds.name,
        "original_filename": ds.original_filename,
        "table_name": ds.table_name,
        "status": ds.status,
        "row_count": ds.row_count,
        "column_count": ds.column_count,
        "created_at": ds.created_at,
    }


def dataset_detail(ds: Dataset) -> dict:
    return {**dataset_summary(ds), "columns": ds.columns, "profile": ds.profile, "insights": ds.insights}


def _analyze(ds: Dataset) -> None:
    # One read-only session for all profiling + insight queries (far fewer round trips to the DB).
    with readonly_session(ds.schema_name, timeout_ms=30000) as s:
        ds.profile = build_profile(s, ds.table_name, ds.columns)
        ds.insights = generate_insights(s, ds.table_name, ds.profile)


@router.post("")
def upload_dataset(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    filename = Path(file.filename or "data.csv").name
    if Path(filename).suffix.lower() not in (".csv", ".tsv", ".txt", ".xlsx", ".xlsm"):
        raise HTTPException(400, "Unsupported file type. Upload a .csv or .xlsx file.")
    content = file.file.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(400, f"File is larger than {settings.MAX_UPLOAD_MB} MB.")
    if not content:
        raise HTTPException(400, "The file is empty.")

    schema = f"u{user.id}"
    ds = Dataset(user_id=user.id, name=Path(filename).stem[:255], original_filename=filename, schema_name=schema)
    try:
        info = ingest(content, filename, schema)
        ds.table_name = info["table_name"]
        ds.columns = info["columns"]
        ds.row_count = info["row_count"]
        ds.column_count = len(info["columns"])
        _analyze(ds)
        ds.status = "ready"
    except IngestionError as e:
        drop_table(schema, ds.table_name)
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        log.exception("upload failed")
        drop_table(schema, ds.table_name)
        raise HTTPException(500, f"Processing failed: {e}") from e

    db.add(ds)
    db.commit()
    db.refresh(ds)
    return dataset_detail(ds)


@router.get("")
def list_datasets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Dataset).where(Dataset.user_id == user.id).order_by(Dataset.created_at.desc()))
    return [dataset_summary(ds) for ds in rows]


@router.get("/{dataset_id}")
def get_dataset(ds: Dataset = Depends(owned_dataset)):
    return dataset_detail(ds)


@router.get("/{dataset_id}/rows")
def preview_rows(
    ds: Dataset = Depends(owned_dataset),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    try:
        return run_query(ds.schema_name, f"SELECT * FROM {quote_ident(ds.table_name)} LIMIT {limit} OFFSET {offset}")
    except QueryExecutionError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/{dataset_id}/analyze")
def reanalyze(ds: Dataset = Depends(owned_dataset), db: Session = Depends(get_db)):
    _analyze(ds)
    db.commit()
    return dataset_detail(ds)


@router.post("/{dataset_id}/summary")
def summarize(ds: Dataset = Depends(owned_dataset), db: Session = Depends(get_db)):
    """Write the AI executive summary for the computed insights (cached on the dataset)."""
    if not ds.insights:
        return {"summary": None}
    if not ds.insights.get("summary"):
        summary = summarize_insights(ds.insights["items"])
        if summary:
            ds.insights = {**ds.insights, "summary": summary}  # reassign so the JSONB change is persisted
            db.commit()
    return {"summary": ds.insights.get("summary")}


@router.delete("/{dataset_id}")
def delete_dataset(ds: Dataset = Depends(owned_dataset), db: Session = Depends(get_db)):
    drop_table(ds.schema_name, ds.table_name)
    db.delete(ds)
    db.commit()
    return {"ok": True}
