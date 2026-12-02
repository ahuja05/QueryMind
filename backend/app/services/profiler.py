"""Data profiling done entirely in SQL: one aggregate pass plus batched UNION ALL queries."""
import re

from app.services.executor import ReadOnlySession, run_query
from app.services.executor import quote_ident as q

NUMERIC = {"integer", "float"}
_ID_NAME = re.compile(r"(^id$|_id$|^id_|uuid|guid)")
# Matched as whole name parts, so "delivery_days" stays a measure while "order_month" doesn't.
_CATEGORY_TIME_NAME = re.compile(r"(^|_)(year|month|quarter|week|day|weekday|hour)(_|$)")
_NOT_MEASURE_NAME = re.compile(r"(^|_)(zip|zipcode|pin|pincode|postal|phone|mobile|code|lat|latitude|lon|lng|longitude)(_|$)")


def _assign_role(col: dict, row_count: int) -> str:
    name, t = col["name"], col["type"]
    distinct, non_null = col.get("distinct") or 0, col.get("non_null") or 0
    if t in ("date", "datetime"):
        return "date"
    if t == "boolean":
        return "boolean"
    if _ID_NAME.search(name) and distinct >= 0.9 * max(non_null, 1):
        return "id"
    if t in NUMERIC:
        if _CATEGORY_TIME_NAME.search(name):
            return "category" if distinct <= 60 else "attribute"
        if _NOT_MEASURE_NAME.search(name):
            return "attribute"
        if t == "integer" and row_count > 50 and distinct == non_null == row_count:
            return "id"
        return "measure"
    if 2 <= distinct <= 50 and distinct < max(non_null, 1) * 0.8:
        return "category"
    if distinct >= 0.9 * max(non_null, 1):
        return "identifier_text"
    return "text"


def build_profile(s: ReadOnlySession, table: str, columns: list[dict]) -> dict:
    t = q(table)

    # 1) One pass over the table for every per-column aggregate.
    exprs = ["COUNT(*) AS row_count"]
    for i, c in enumerate(columns):
        col = q(c["name"])
        exprs += [f"COUNT({col}) AS c{i}_nn", f"COUNT(DISTINCT {col}) AS c{i}_d"]
        if c["type"] in NUMERIC:
            exprs += [
                f"MIN({col}) AS c{i}_min",
                f"MAX({col}) AS c{i}_max",
                f"CAST(AVG({col}) AS DOUBLE PRECISION) AS c{i}_mean",
                f"CAST(STDDEV_SAMP({col}) AS DOUBLE PRECISION) AS c{i}_std",
                f"PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY {col}) AS c{i}_p25",
                f"PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY {col}) AS c{i}_p50",
                f"PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY {col}) AS c{i}_p75",
            ]
        elif c["type"] in ("date", "datetime"):
            exprs += [f"MIN({col}) AS c{i}_min", f"MAX({col}) AS c{i}_max"]
        elif c["type"] == "text":
            exprs += [
                f"CAST(AVG(LENGTH({col})) AS DOUBLE PRECISION) AS c{i}_avglen",
                f"MAX(LENGTH({col})) AS c{i}_maxlen",
            ]
    agg = s.one(f"SELECT {', '.join(exprs)} FROM {t}")
    row_count = agg.get("row_count") or 0

    dup = s.one(
        f"SELECT (SELECT COUNT(*) FROM {t}) - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM {t}) d) AS dups"
    )

    profiled = []
    for i, c in enumerate(columns):
        nn = agg.get(f"c{i}_nn") or 0
        p = {
            **c,
            "non_null": nn,
            "nulls": row_count - nn,
            "null_pct": round(100 * (row_count - nn) / row_count, 2) if row_count else 0,
            "distinct": agg.get(f"c{i}_d") or 0,
        }
        for key in ("min", "max", "mean", "std", "p25", "p50", "p75", "avglen", "maxlen"):
            if f"c{i}_{key}" in agg:
                p[key] = agg[f"c{i}_{key}"]
        p["role"] = _assign_role(p, row_count)
        profiled.append(p)

    # 2) Top values for low/medium-cardinality columns, batched into one UNION ALL.
    top_parts = []
    for i, p in enumerate(profiled):
        if p["type"] in ("text", "boolean") or p["role"] == "category":
            col = q(p["name"])
            top_parts.append(
                f"(SELECT {i} AS idx, CAST({col} AS TEXT) AS value, COUNT(*) AS n FROM {t} "
                f"WHERE {col} IS NOT NULL GROUP BY {col} ORDER BY n DESC LIMIT 5)"
            )
    if top_parts:
        for r in s.records(" UNION ALL ".join(top_parts), max_rows=5000):
            profiled[r["idx"]].setdefault("top_values", []).append({"value": r["value"], "count": r["n"]})

    # 3) 10-bin histograms for numeric columns, also one query.
    hist_parts, bounds = [], {}
    for i, p in enumerate(profiled):
        if p["type"] in NUMERIC and p.get("min") is not None and p.get("max") is not None and p["max"] > p["min"]:
            lo, hi = float(p["min"]), float(p["max"])
            bounds[i] = (lo, hi)
            col = q(p["name"])
            hist_parts.append(
                f"(SELECT {i} AS idx, LEAST(WIDTH_BUCKET(CAST({col} AS DOUBLE PRECISION), {lo!r}, {hi!r}, 10), 10) AS b, "
                f"COUNT(*) AS n FROM {t} WHERE {col} IS NOT NULL GROUP BY 2)"
            )
    if hist_parts:
        counts: dict[int, dict[int, int]] = {}
        for r in s.records(" UNION ALL ".join(hist_parts), max_rows=5000):
            counts.setdefault(r["idx"], {})
            counts[r["idx"]][r["b"]] = counts[r["idx"]].get(r["b"], 0) + r["n"]
        for i, (lo, hi) in bounds.items():
            width = (hi - lo) / 10
            profiled[i]["histogram"] = [
                {"bin": _fmt(lo + b * width), "from": lo + b * width, "to": lo + (b + 1) * width,
                 "count": counts.get(i, {}).get(b + 1, 0)}
                for b in range(10)
            ]

    return {
        "row_count": row_count,
        "column_count": len(columns),
        "duplicate_rows": dup.get("dups") or 0,
        "columns": profiled,
    }


def sample_rows(schema: str, table: str, n: int = 3) -> dict:
    return run_query(schema, f"SELECT * FROM {q(table)} LIMIT {int(n)}")


def _fmt(x: float) -> str:
    ax = abs(x)
    if ax >= 1e9:
        return f"{x / 1e9:.1f}B"
    if ax >= 1e6:
        return f"{x / 1e6:.1f}M"
    if ax >= 1e3:
        return f"{x / 1e3:.1f}K"
    if ax >= 10 or x == int(x):
        return f"{x:.0f}"
    return f"{x:.2f}"
