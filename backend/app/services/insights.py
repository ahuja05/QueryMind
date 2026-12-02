"""Automatic insights.

Every number is computed by a SQL query we generate (shown to the user for trust).
The LLM, when configured, only writes a short executive summary of these findings,
so it can't invent numbers.
"""
import logging
from datetime import date, datetime

from app.services import llm
from app.services.executor import QueryExecutionError, ReadOnlySession
from app.services.executor import quote_ident as q
from app.services.profiler import _fmt

log = logging.getLogger(__name__)

_PREFERRED_MEASURES = (
    "revenue", "sales", "amount", "total", "profit", "income", "spend", "salary", "cost", "fare", "value", "price", "score",
)


def fmt(x) -> str:
    if x is None:
        return "n/a"
    return _fmt(float(x))


def pct(x) -> str:
    return "n/a" if x is None else f"{float(x):.1f}%"


def label(name: str) -> str:
    return name.replace("_", " ")


def _pick_measure(cols: list[dict]) -> dict | None:
    measures = [c for c in cols if c["role"] == "measure"]
    if not measures:
        return None
    # Keywords in priority order: "revenue" beats "unit_price" even if price comes first in the file.
    for keyword in _PREFERRED_MEASURES:
        for c in measures:
            if keyword in c["name"]:
                return c
    floats = [c for c in measures if c["type"] == "float"]
    return (floats or measures)[0]


def _period_label(value: str, grain: str) -> str:
    try:
        d = datetime.fromisoformat(str(value)) if "T" in str(value) or " " in str(value) else date.fromisoformat(str(value)[:10])
    except ValueError:
        return str(value)
    if grain == "year":
        return d.strftime("%Y")
    if grain == "month":
        return d.strftime("%b %Y")
    return d.strftime("%d %b %Y")


def _insight(kind, title, text, sql=None, chart=None, severity="info"):
    return {"kind": kind, "title": title, "text": text, "sql": sql, "chart": chart, "severity": severity}


# ---------------------------------------------------------------- generators

def overview(profile, cols, table):
    n_num = sum(c["role"] == "measure" for c in cols)
    n_cat = sum(c["role"] == "category" for c in cols)
    n_date = sum(c["role"] == "date" for c in cols)
    return _insight(
        "overview",
        "Dataset overview",
        f"**{profile['row_count']:,} rows** and **{profile['column_count']} columns**: "
        f"{n_num} numeric measures, {n_cat} categories and {n_date} date columns.",
        sql=f"SELECT COUNT(*) AS rows FROM {q(table)}",
    )


def data_quality(profile, cols, table):
    issues = [c for c in cols if c["null_pct"] >= 5]
    dups = profile["duplicate_rows"]
    if not issues and not dups:
        return _insight("quality", "Data quality looks clean",
                        "No columns with significant missing values and no duplicate rows.", severity="positive")
    parts = []
    if issues:
        worst = sorted(issues, key=lambda c: -c["null_pct"])[:4]
        parts.append("Missing values in " + ", ".join(f"**{label(c['name'])}** ({pct(c['null_pct'])})" for c in worst))
    if dups:
        parts.append(f"**{dups:,} duplicate rows** ({pct(100 * dups / max(profile['row_count'], 1))} of data)")
    nulls_sql = ",\n  ".join(
        f"ROUND(100.0 * COUNT(*) FILTER (WHERE {q(c['name'])} IS NULL) / COUNT(*), 2) AS {q(c['name'] + '_null_pct')}"
        for c in (issues or cols[:5])
    )
    chart = None
    if issues:
        chart = {"type": "bar", "x": "column", "y": ["missing_pct"],
                 "data": [{"column": c["name"], "missing_pct": c["null_pct"]} for c in sorted(issues, key=lambda c: -c["null_pct"])[:10]]}
    return _insight("quality", "Data quality warnings", ". ".join(parts) + ".",
                    sql=f"SELECT\n  {nulls_sql}\nFROM {q(table)}", chart=chart, severity="warning")


def time_trend(s, table, cols, measure):
    dates = [c for c in cols if c["role"] == "date" and c["distinct"] > 3 and c.get("min") and c.get("max")]
    if not dates:
        return None
    d = dates[0]
    try:
        span = (date.fromisoformat(str(d["max"])[:10]) - date.fromisoformat(str(d["min"])[:10])).days
    except ValueError:
        return None
    grain = "year" if span > 3 * 365 else "month" if span > 62 else "week" if span > 14 else "day"
    value_expr = f"SUM({q(measure['name'])})" if measure else "COUNT(*)"
    value_name = label(measure["name"]) if measure else "row count"
    sql = (
        f"WITH series AS (\n"
        f"  SELECT DATE_TRUNC('{grain}', {q(d['name'])}) AS period, {value_expr} AS value\n"
        f"  FROM {q(table)}\n  WHERE {q(d['name'])} IS NOT NULL\n  GROUP BY 1\n)\n"
        f"SELECT period, value,\n"
        f"  ROUND(CAST(100.0 * (value - LAG(value) OVER (ORDER BY period))\n"
        f"        / NULLIF(LAG(value) OVER (ORDER BY period), 0) AS NUMERIC), 1) AS pct_change\n"
        f"FROM series\nORDER BY period"
    )
    rows = s.records(sql, max_rows=500)
    if len(rows) < 2:
        return None
    for r in rows:
        r["label"] = _period_label(r["period"], grain)
    first, last = rows[0], rows[-1]
    change = (100 * (last["value"] - first["value"]) / first["value"]) if first["value"] else None
    peak = max(rows, key=lambda r: r["value"] or 0)
    drops = [r for r in rows if r["pct_change"] is not None and r["pct_change"] < 0]
    text = (f"**{value_name.capitalize()}** went from {fmt(first['value'])} ({first['label']}) to "
            f"{fmt(last['value'])} ({last['label']})")
    text += f", a **{change:+.1f}%** change." if change is not None else "."
    text += f" Peak {grain}: **{peak['label']}** ({fmt(peak['value'])})."
    if drops:
        worst = min(drops, key=lambda r: r["pct_change"])
        text += f" Sharpest drop: **{worst['pct_change']:.1f}%** in {worst['label']}."
    severity = "positive" if change is not None and change > 0 else "warning" if change is not None and change < -10 else "info"
    return _insight(
        "trend", f"{value_name.capitalize()} over time ({grain}ly)", text, sql=sql,
        chart={"type": "line", "x": "label", "y": ["value"], "data": [{"label": r["label"], "value": r["value"]} for r in rows]},
        severity=severity,
    )


def category_breakdown(s, table, cat, measure):
    value_expr = f"SUM({q(measure['name'])})" if measure else "COUNT(*)"
    value_name = label(measure["name"]) if measure else "rows"
    sql = (
        f"SELECT {q(cat['name'])} AS category,\n"
        f"  {value_expr} AS value,\n"
        f"  ROUND(CAST(100.0 * {value_expr} / NULLIF(SUM({value_expr}) OVER (), 0) AS NUMERIC), 1) AS share_pct\n"
        f"FROM {q(table)}\nWHERE {q(cat['name'])} IS NOT NULL\nGROUP BY 1\nORDER BY value DESC NULLS LAST\nLIMIT 10"
    )
    rows = s.records(sql, max_rows=10)
    if len(rows) < 2:
        return None
    top, second = rows[0], rows[1]
    text = (f"**{top['category']}** leads {value_name} with **{pct(top['share_pct'])}** of the total "
            f"({fmt(top['value'])}), followed by {second['category']} ({pct(second['share_pct'])}).")
    if cat["distinct"] > 10:
        text += f" Showing top 10 of {cat['distinct']} values."
    chart_type = "pie" if cat["distinct"] <= 6 else "bar"
    return _insight(
        "breakdown", f"{value_name.capitalize()} by {label(cat['name'])}", text, sql=sql,
        chart={"type": chart_type, "x": "category", "y": ["value"],
               "data": [{"category": str(r["category"]), "value": r["value"]} for r in rows]},
        severity="warning" if (top["share_pct"] or 0) >= 50 else "info",
    )


def category_average_spread(s, table, cat, measure):
    sql = (
        f"SELECT {q(cat['name'])} AS category,\n"
        f"  ROUND(CAST(AVG({q(measure['name'])}) AS NUMERIC), 2) AS avg_value,\n"
        f"  COUNT(*) AS rows\n"
        f"FROM {q(table)}\nWHERE {q(cat['name'])} IS NOT NULL\nGROUP BY 1\nHAVING COUNT(*) >= 5\nORDER BY avg_value DESC"
    )
    rows = s.records(sql, max_rows=50)
    if len(rows) < 2:
        return None
    hi, lo = rows[0], rows[-1]
    if not lo["avg_value"] or not hi["avg_value"]:
        return None
    ratio = hi["avg_value"] / lo["avg_value"]
    if ratio < 1.2:
        return None
    return _insight(
        "spread", f"Average {label(measure['name'])} by {label(cat['name'])}",
        f"Average {label(measure['name'])} is highest for **{hi['category']}** ({fmt(hi['avg_value'])}) and lowest for "
        f"**{lo['category']}** ({fmt(lo['avg_value'])}), a **{ratio:.1f}x** difference.",
        sql=sql,
        chart={"type": "bar", "x": "category", "y": ["avg_value"],
               "data": [{"category": str(r["category"]), "avg_value": r["avg_value"]} for r in rows[:15]]},
    )


def boolean_rate(s, table, flag, cat):
    col = q(flag["name"])
    if cat:
        sql = (
            f"SELECT {q(cat['name'])} AS category,\n"
            f"  ROUND(CAST(100.0 * AVG(CASE WHEN {col} THEN 1 ELSE 0 END) AS NUMERIC), 1) AS rate_pct,\n"
            f"  COUNT(*) AS rows\n"
            f"FROM {q(table)}\nWHERE {col} IS NOT NULL AND {q(cat['name'])} IS NOT NULL\n"
            f"GROUP BY 1\nHAVING COUNT(*) >= 5\nORDER BY rate_pct DESC\nLIMIT 10"
        )
    else:
        sql = (f"SELECT ROUND(CAST(100.0 * AVG(CASE WHEN {col} THEN 1 ELSE 0 END) AS NUMERIC), 1) AS rate_pct\n"
               f"FROM {q(table)}\nWHERE {col} IS NOT NULL")
    overall = s.records(
        f"SELECT ROUND(CAST(100.0 * AVG(CASE WHEN {col} THEN 1 ELSE 0 END) AS NUMERIC), 1) AS r FROM {q(table)}"
    )[0]["r"]
    if overall is None:
        return None
    text = f"**{pct(overall)}** of rows have **{label(flag['name'])} = true**."
    chart = None
    if cat:
        rows = s.records(sql, max_rows=10)
        if len(rows) >= 2:
            text += (f" Highest in **{rows[0]['category']}** ({pct(rows[0]['rate_pct'])}), "
                     f"lowest in {rows[-1]['category']} ({pct(rows[-1]['rate_pct'])}).")
            chart = {"type": "bar", "x": "category", "y": ["rate_pct"],
                     "data": [{"category": str(r["category"]), "rate_pct": r["rate_pct"]} for r in rows]}
    return _insight("rate", f"{label(flag['name']).capitalize()} rate", text, sql=sql, chart=chart)


def correlations(s, table, cols):
    measures = [c for c in cols if c["role"] == "measure" and (c.get("std") or 0) > 0][:8]
    if len(measures) < 2:
        return None
    pairs = [(a, b) for i, a in enumerate(measures) for b in measures[i + 1:]]
    # Short aliases: Postgres truncates identifiers over 63 chars.
    exprs = ",\n  ".join(
        f"-- {a['name']} vs {b['name']}\n  ROUND(CAST(CORR({q(a['name'])}, {q(b['name'])}) AS NUMERIC), 3) AS r{k}"
        for k, (a, b) in enumerate(pairs)
    )
    sql = f"SELECT\n  {exprs}\nFROM {q(table)}"
    row = s.records(sql, max_rows=1)[0]
    found = []
    for k, (a, b) in enumerate(pairs):
        r = row.get(f"r{k}")
        if r is not None and abs(r) >= 0.6:
            found.append((abs(r), r, a, b))
    if not found:
        return None
    found.sort(key=lambda x: -x[0])
    _, r, a, b = found[0]
    parts = [f"**{label(x['name'])}** & **{label(y['name'])}** (r = {v:+.2f})" for _, v, x, y in found[:3]]
    text = "Strong relationships: " + "; ".join(parts) + "."
    text += " Correlation is not causation. Some pairs may be derived from each other (e.g. price × quantity)."
    points = s.records(
        f"SELECT {q(a['name'])} AS x, {q(b['name'])} AS y FROM {q(table)} "
        f"WHERE {q(a['name'])} IS NOT NULL AND {q(b['name'])} IS NOT NULL ORDER BY RANDOM() LIMIT 300",
        max_rows=300,
    )
    return _insight(
        "correlation", "Correlated measures", text, sql=sql,
        chart={"type": "scatter", "x": "x", "y": ["y"], "xLabel": a["name"], "yLabel": b["name"], "data": points},
    )


def outliers(s, table, cols):
    measures = [c for c in cols if c["role"] == "measure" and c.get("p25") is not None and c.get("p75") is not None]
    bounds = {}
    for c in measures:
        iqr = c["p75"] - c["p25"]
        if iqr > 0:  # 3x IQR flags only *extreme* values; 1.5x is too noisy on skewed business data
            bounds[c["name"]] = (c["p25"] - 3 * iqr, c["p75"] + 3 * iqr)
    if not bounds:
        return None
    exprs = ",\n  ".join(
        f"COUNT(*) FILTER (WHERE {q(n)} < {lo!r} OR {q(n)} > {hi!r}) AS {q(n)}" for n, (lo, hi) in bounds.items()
    )
    sql = f"-- Extreme outliers: outside [Q1 - 3*IQR, Q3 + 3*IQR]\nSELECT\n  {exprs}\nFROM {q(table)}"
    row = s.records(sql, max_rows=1)[0]
    by_name = {c["name"]: c for c in measures}
    flagged = []
    for n, count in row.items():
        share = 100 * (count or 0) / max(by_name[n]["non_null"], 1)
        if count:
            flagged.append((share, n, count))
    if not flagged:
        return None
    flagged.sort(reverse=True)
    share, n, count = flagged[0]
    c = by_name[n]
    lo, hi = bounds[n]
    if lo < float(c["min"]):
        rng = f"above {fmt(hi)}"
    else:
        rng = f"outside {fmt(lo)} to {fmt(hi)}"
    text = (f"**{label(n)}** has **{count:,} extreme values** ({share:.1f}% of rows) {rng}; "
            f"the max is **{fmt(c['max'])}** vs a median of {fmt(c['p50'])}. Worth checking for bulk orders or data-entry errors.")
    if len(flagged) > 1:
        text += " Also: " + ", ".join(f"{label(m)} ({count_:,})" for _, m, count_ in flagged[1:4]) + "."
    chart = {"type": "bar", "x": "bin", "y": ["count"], "data": c.get("histogram", [])} if c.get("histogram") else None
    return _insight("outliers", f"Outliers in {label(n)}", text, sql=sql, chart=chart, severity="warning")


# ---------------------------------------------------------------- orchestration

def generate_insights(s: ReadOnlySession, table: str, profile: dict) -> dict:
    cols = profile["columns"]
    measure = _pick_measure(cols)
    cats = sorted([c for c in cols if c["role"] == "category"], key=lambda c: c["distinct"])
    flags = [c for c in cols if c["role"] == "boolean" and c["distinct"] == 2]

    # For comparisons, try a few low-cardinality categories and keep the most contrasting one
    # (a 4.9x spread across product categories beats a 1.05x spread across two channels).
    compare_cats = [c for c in cats if c["distinct"] <= 12][:4]

    items = [overview(profile, cols, table), data_quality(profile, cols, table)]
    tasks = [lambda: time_trend(s, table, cols, measure)]
    tasks += [lambda c=c: category_breakdown(s, table, c, measure) for c in cats[:3]]
    if measure and compare_cats:
        tasks.append(lambda: _most_contrasting(
            [category_average_spread(s, table, c, measure) for c in compare_cats], _ratio))
    for f in flags[:2]:
        if compare_cats:
            tasks.append(lambda f=f: _most_contrasting([boolean_rate(s, table, f, c) for c in compare_cats], _spread))
        else:
            tasks.append(lambda f=f: boolean_rate(s, table, f, None))
    tasks += [lambda: correlations(s, table, cols), lambda: outliers(s, table, cols)]

    for task in tasks:
        try:
            result = task()
            if result:
                items.append(result)
        except QueryExecutionError as e:  # one failing insight shouldn't sink the rest
            log.warning("insight query failed: %s", e)

    for i, item in enumerate(items):
        item["id"] = f"i{i}"

    # The LLM summary is generated separately (summarize_insights) so uploads never wait on the LLM.
    return {"summary": None, "items": items}


def _chart_values(insight: dict) -> list[float]:
    chart = insight.get("chart") or {}
    key = (chart.get("y") or [None])[0]
    return [d[key] for d in chart.get("data", []) if isinstance(d.get(key), (int, float))]


def _ratio(insight: dict) -> float:
    vals = _chart_values(insight)
    return max(vals) / min(vals) if vals and min(vals) > 0 else 0.0


def _spread(insight: dict) -> float:
    vals = _chart_values(insight)
    return max(vals) - min(vals) if vals else 0.0


def _most_contrasting(candidates: list[dict | None], score) -> dict | None:
    found = [c for c in candidates if c]
    return max(found, key=score) if found else None


def summarize_insights(items: list[dict]) -> str | None:
    if not llm.is_configured():
        return None
    findings = "\n".join(f"- {it['title']}: {it['text'].replace('**', '')}" for it in items)
    try:
        return llm.complete(
            "You are a senior data analyst writing for a busy business reader.",
            "Write a 2-3 sentence executive summary of these automatically computed findings. "
            "Use only numbers that appear below; do not invent any, and do not add currency symbols. "
            "Plain text, no bullet points.\n\n" + findings,
            effort="low",
        ).strip()
    except llm.LLMError as e:
        log.warning("summary failed: %s", e)
        return None
