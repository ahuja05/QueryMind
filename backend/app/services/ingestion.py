"""CSV/Excel -> cleaned DataFrame -> typed Postgres table (loaded with COPY)."""
import csv
import io
import re
import warnings
from pathlib import Path

import pandas as pd

from app.core.db import engine
from app.services.executor import quote_ident


class IngestionError(Exception):
    pass


SQL_TYPES = {
    "integer": "BIGINT",
    "float": "DOUBLE PRECISION",
    "boolean": "BOOLEAN",
    "date": "DATE",
    "datetime": "TIMESTAMP",
    "text": "TEXT",
}

# Postgres reserved words that would force users (and the LLM) to quote column names.
_RESERVED = {
    "all", "analyse", "analyze", "and", "any", "array", "as", "asc", "asymmetric", "both", "case", "cast", "check",
    "collate", "column", "constraint", "create", "current_date", "current_role", "current_time", "current_timestamp",
    "current_user", "default", "deferrable", "desc", "distinct", "do", "else", "end", "except", "false", "fetch", "for",
    "foreign", "from", "grant", "group", "having", "in", "initially", "intersect", "into", "lateral", "leading", "limit",
    "localtime", "localtimestamp", "not", "null", "offset", "on", "only", "or", "order", "placing", "primary",
    "references", "returning", "select", "session_user", "some", "symmetric", "table", "then", "to", "trailing", "true",
    "union", "unique", "user", "using", "variadic", "when", "where", "window", "with",
}

_NUM_JUNK = re.compile(r"[,\s$€£₹%]")
_MAX_ROWS = 2_000_000


def slugify(name: str, max_len: int = 55) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")
    if not s:
        s = "col"
    if s[0].isdigit():
        s = "c_" + s
    s = s[:max_len].rstrip("_")
    if s in _RESERVED:
        s = s + "_col"
    return s


def clean_column_names(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for n in names:
        base = slugify(n)
        if base in seen:
            seen[base] += 1
            base = f"{base}_{seen[base]}"
        else:
            seen[base] = 1
        out.append(base)
    return out


def read_file(content: bytes, filename: str) -> pd.DataFrame:
    ext = Path(filename).suffix.lower()
    try:
        if ext == ".csv" or ext == ".txt" or ext == ".tsv":
            text_sample = None
            for enc in ("utf-8-sig", "latin-1"):
                try:
                    text_sample = content[:65536].decode(enc)
                    encoding = enc
                    break
                except UnicodeDecodeError:
                    continue
            try:
                delimiter = csv.Sniffer().sniff(text_sample, delimiters=",;\t|").delimiter
            except csv.Error:
                delimiter = ","
            return pd.read_csv(io.BytesIO(content), sep=delimiter, encoding=encoding, dtype=str, keep_default_na=False)
        if ext in (".xlsx", ".xlsm"):
            return pd.read_excel(io.BytesIO(content), sheet_name=0, dtype=object)
    except Exception as e:
        raise IngestionError(f"Could not read the file: {e}") from e
    raise IngestionError("Unsupported file type. Upload a .csv or .xlsx file.")


def _numeric_type(num: pd.Series) -> tuple[pd.Series, str]:
    nn = num.dropna()
    if len(nn) and (nn % 1 == 0).all() and nn.abs().max() < 2**53:
        return num.round().astype("Int64"), "integer"
    return num.astype("float64"), "float"


def infer_column(s: pd.Series) -> tuple[pd.Series, str]:
    """Detect the most specific type that fits >=95% of non-empty values."""
    if pd.api.types.is_bool_dtype(s):
        return s.astype("boolean"), "boolean"
    if pd.api.types.is_numeric_dtype(s):
        return _numeric_type(pd.to_numeric(s, errors="coerce"))
    if pd.api.types.is_datetime64_any_dtype(s):
        dt = pd.to_datetime(s, errors="coerce", utc=True).dt.tz_localize(None)
        nn = dt.dropna()
        return dt, "date" if len(nn) and (nn.dt.normalize() == nn).all() else "datetime"

    st = s.map(lambda v: None if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip())
    st = st.mask(st.isin(["", "NA", "N/A", "n/a", "null", "NULL", "None", "nan", "NaN", "-"]))
    nn = st.dropna()
    if nn.empty:
        return st.astype("string"), "text"

    low = nn.str.lower()
    if low.isin(["true", "false", "yes", "no"]).all():
        mapped = st.str.lower().map({"true": True, "yes": True, "false": False, "no": False})
        return mapped.astype("boolean"), "boolean"

    # Codes with leading zeros (zip, phone, ids) must stay text.
    if not nn.str.match(r"^0\d").any():
        num = pd.to_numeric(st.str.replace(_NUM_JUNK, "", regex=True), errors="coerce")
        if num.notna().sum() >= 0.95 * len(nn):
            return _numeric_type(num)

    looks_datey = nn.str.contains(r"\d").mean() > 0.9 and nn.str.len().between(6, 40).mean() > 0.9
    if looks_datey:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            dt = pd.to_datetime(st, errors="coerce", format="mixed", utc=True)
        if dt.notna().sum() >= 0.9 * len(nn):
            dt = dt.dt.tz_localize(None)
            dnn = dt.dropna()
            return dt, "date" if (dnn.dt.normalize() == dnn).all() else "datetime"

    return st.astype("string"), "text"


def _python_values(s: pd.Series, col_type: str) -> list:
    out = []
    for v in s.tolist():
        if v is None or v is pd.NA or v is pd.NaT or (isinstance(v, float) and (v != v or v in (float("inf"), float("-inf")))):
            out.append(None)
        elif col_type == "integer":
            out.append(int(v))
        elif col_type == "float":
            out.append(float(v))
        elif col_type == "boolean":
            out.append(bool(v))
        elif col_type == "date":
            out.append(v.date())
        elif col_type == "datetime":
            out.append(v.to_pydatetime())
        else:
            out.append(str(v))
    return out


def prepare_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    df = df.dropna(axis=1, how="all")
    original = [str(c) for c in df.columns]
    df.columns = clean_column_names(original)
    columns, converted = [], {}
    for orig, name in zip(original, df.columns):
        series, col_type = infer_column(df[name])
        converted[name] = series
        columns.append({"name": name, "original": orig, "type": col_type})
    out = pd.DataFrame(converted)
    # Drop rows where every value is empty.
    out = out[out.notna().any(axis=1)].reset_index(drop=True)
    return out, columns


def load_into_postgres(df: pd.DataFrame, columns: list[dict], schema: str, base_name: str) -> str:
    """Create the table (first free name: base, base_2, ...) and bulk-load it with COPY. Returns the table name."""
    col_defs = ", ".join(f"{quote_ident(c['name'])} {SQL_TYPES[c['type']]}" for c in columns)
    col_list = ", ".join(quote_ident(c["name"]) for c in columns)
    values = [_python_values(df[c["name"]], c["type"]) for c in columns]

    raw = engine.raw_connection()
    try:
        pg = raw.driver_connection
        with pg.transaction():
            with pg.cursor() as cur:
                cur.execute(f"CREATE SCHEMA IF NOT EXISTS {quote_ident(schema)}")
                cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = %s", (schema,))
                existing = {r[0] for r in cur.fetchall()}
                table, i = base_name, 2
                while table in existing:
                    table, i = f"{base_name}_{i}", i + 1
                cur.execute(f"CREATE TABLE {quote_ident(schema)}.{quote_ident(table)} ({col_defs})")
                with cur.copy(f"COPY {quote_ident(schema)}.{quote_ident(table)} ({col_list}) FROM STDIN") as copy:
                    for row in zip(*values):
                        copy.write_row(row)
    finally:
        raw.close()
    return table


def drop_table(schema: str, table: str) -> None:
    if not table:
        return
    with engine.begin() as conn:
        conn.exec_driver_sql(f"DROP TABLE IF EXISTS {quote_ident(schema)}.{quote_ident(table)}")


def ingest(content: bytes, filename: str, schema: str) -> dict:
    df = read_file(content, filename)
    if df.empty or len(df.columns) == 0:
        raise IngestionError("The file has no data.")
    if len(df) > _MAX_ROWS:
        raise IngestionError(f"Files are limited to {_MAX_ROWS:,} rows.")
    if len(df.columns) > 150:
        raise IngestionError("Files are limited to 150 columns.")

    df, columns = prepare_dataframe(df)
    if df.empty:
        raise IngestionError("The file has no data rows.")

    table = load_into_postgres(df, columns, schema, slugify(Path(filename).stem, max_len=40) or "data")
    return {"table_name": table, "columns": columns, "row_count": len(df)}
