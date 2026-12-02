"""Pick a sensible default chart for a query result based on its shape."""
import re

_DATE_LIKE = re.compile(r"^\d{4}-\d{2}(-\d{2})?([T ]\d{2}:\d{2}.*)?$")


def _is_numeric(rows, i) -> bool:
    vals = [r[i] for r in rows if r[i] is not None]
    return bool(vals) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals)


def choose_chart(columns: list[str], rows: list[list]) -> dict | None:
    if not rows or not columns:
        return None
    if len(rows) == 1 and len(columns) <= 3 and all(_is_numeric(rows, i) for i in range(len(columns))):
        return {"type": "kpi"}
    if len(columns) < 2 or len(rows) < 2:
        return None

    numeric = [i for i in range(len(columns)) if _is_numeric(rows, i)]
    if not numeric:
        return None
    labels = [i for i in range(len(columns)) if i not in numeric]

    if not labels:
        if len(numeric) >= 2 and len(rows) >= 5:
            return {"type": "scatter", "x": columns[numeric[0]], "y": [columns[numeric[1]]]}
        return None

    x = labels[0]
    ys = [columns[i] for i in numeric][:3]
    xs = [r[x] for r in rows if r[x] is not None]
    if xs and all(isinstance(v, str) and _DATE_LIKE.match(v) for v in xs):
        return {"type": "line", "x": columns[x], "y": ys}
    if len(rows) > 60:
        return None
    if len(rows) <= 6 and len(ys) == 1 and all((r[numeric[0]] or 0) >= 0 for r in rows):
        return {"type": "pie", "x": columns[x], "y": ys}
    return {"type": "bar", "x": columns[x], "y": ys}
