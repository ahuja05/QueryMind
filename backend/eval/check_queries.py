"""Sanity check that every SQL query the app relies on runs: gold benchmark SQL + all insight/profile SQL.

Needs no LLM. Usage (from backend/):  python eval/check_queries.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from app.services import insights as ins  # noqa: E402
from app.services.executor import QueryExecutionError, readonly_session  # noqa: E402
from app.services.profiler import build_profile  # noqa: E402
from run_eval import SCHEMA, TABLE, ensure_table  # noqa: E402


def main():
    columns = ensure_table(reload=False)
    failures = 0

    print("== Gold benchmark queries ==")
    questions = json.loads((Path(__file__).parent / "questions.json").read_text())
    with readonly_session(SCHEMA, timeout_ms=30000) as s:
        for q in questions:
            try:
                res = s.query(q["gold"], max_rows=50)
                first = res["rows"][0] if res["rows"] else None
                print(f"  OK   #{q['id']:>2} rows={res['row_count']:<3} first={first}")
                if not res["rows"]:
                    print("       ^ WARNING: empty result")
            except QueryExecutionError as e:
                failures += 1
                print(f"  FAIL #{q['id']:>2} {e}")

        print("\n== Profile + insight queries ==")
        profile = build_profile(s, TABLE, columns)
        print(f"  profile OK: {profile['row_count']} rows, {len(profile['columns'])} columns, "
              f"{profile['duplicate_rows']} duplicates")

        # Run every insight generator individually so a failure is attributed to its query.
        cols = profile["columns"]
        measure = ins._pick_measure(cols)
        cats = sorted([c for c in cols if c["role"] == "category"], key=lambda c: c["distinct"])
        flags = [c for c in cols if c["role"] == "boolean"]
        checks = [
            ("overview", lambda: ins.overview(profile, cols, TABLE)),
            ("data_quality", lambda: ins.data_quality(profile, cols, TABLE)),
            ("time_trend", lambda: ins.time_trend(s, TABLE, cols, measure)),
            *[(f"breakdown:{c['name']}", lambda c=c: ins.category_breakdown(s, TABLE, c, measure)) for c in cats],
            *[(f"spread:{c['name']}", lambda c=c: ins.category_average_spread(s, TABLE, c, measure)) for c in cats],
            *[(f"rate:{f['name']}", lambda f=f: ins.boolean_rate(s, TABLE, f, cats[0])) for f in flags],
            ("correlations", lambda: ins.correlations(s, TABLE, cols)),
            ("outliers", lambda: ins.outliers(s, TABLE, cols)),
        ]
        for name, fn in checks:
            try:
                out = fn()
                status = "OK  " if out else "SKIP"
                text = out["text"].replace("**", "")[:110] if out else "(no notable finding)"
                print(f"  {status} {name:<26} {text}")
                if out and out.get("sql"):
                    s.query(out["sql"], max_rows=5)  # the SQL shown to users must itself run
            except QueryExecutionError as e:
                failures += 1
                print(f"  FAIL {name:<26} {e}")

    print(f"\n{'All queries ran successfully.' if not failures else f'{failures} FAILURE(S)'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
