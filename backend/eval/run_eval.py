"""Text-to-SQL benchmark: execution accuracy of the NL->SQL pipeline.

For every question we run the hand-written gold SQL and the model's SQL, then compare
the *results* (not the SQL text). A prediction counts as correct when it returns the
same number of rows and every gold column appears among the predicted columns
(order-sensitive only when the gold query orders its output). Extra columns are allowed.

Usage (from backend/):
    python eval/run_eval.py                  # full pipeline (self-correction on)
    python eval/run_eval.py --no-retry       # ablation: single attempt
    python eval/run_eval.py --no-hints       # ablation: schema only, no profile hints/sample rows
    python eval/run_eval.py --sleep 6        # pace requests for free-tier rate limits
"""
import argparse
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import sqlglot  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.db import engine  # noqa: E402
from app.services import llm  # noqa: E402
from app.services.executor import QueryExecutionError, readonly_session, run_query  # noqa: E402
from app.services.ingestion import load_into_postgres, prepare_dataframe, read_file  # noqa: E402
from app.services.nl2sql import TableContext, answer_question  # noqa: E402
from app.services.profiler import build_profile, sample_rows  # noqa: E402

SCHEMA, TABLE = "eval", "ecommerce_orders"
CSV = ROOT.parent / "sample_data" / "ecommerce_orders.csv"


def ensure_table(reload: bool) -> list[dict]:
    df, columns = prepare_dataframe(read_file(CSV.read_bytes(), CSV.name))
    with engine.begin() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM information_schema.tables WHERE table_schema = :s AND table_name = :t"),
            {"s": SCHEMA, "t": TABLE},
        ).first()
        if exists and reload:
            conn.exec_driver_sql(f'DROP TABLE "{SCHEMA}"."{TABLE}"')
            exists = None
    if not exists:
        print(f"Loading {len(df):,} rows into {SCHEMA}.{TABLE} ...")
        load_into_postgres(df, columns, SCHEMA, TABLE)
    return columns


def _norm(v):
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v)
    # A month written as "2024-03" is the same period as DATE_TRUNC's "2024-03-01".
    if len(s) == 7 and s[4] == "-" and s[:4].isdigit() and s[5:].isdigit():
        return s + "-01"
    # "2024-03-01T00:00:00" and "2024-03-01" should match.
    if len(s) >= 10 and s[4] == "-" and s[7] == "-" and s[10:].strip("T :0+") == "":
        return s[:10]
    return s


def _eq(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-3, abs_tol=0.006)
    return a == b


def _col_match(gold_col, pred_col, ordered) -> bool:
    if len(gold_col) != len(pred_col):
        return False
    if not ordered:
        key = lambda v: (v is None, str(type(v)), v if not isinstance(v, float) else round(v, 2))
        gold_col, pred_col = sorted(gold_col, key=key), sorted(pred_col, key=key)
    return all(_eq(a, b) for a, b in zip(gold_col, pred_col))


def results_match(gold: dict, pred: dict, ordered: bool) -> bool:
    if gold["row_count"] != pred["row_count"]:
        return False
    g_cols = [[_norm(r[i]) for r in gold["rows"]] for i in range(len(gold["columns"]))]
    p_cols = [[_norm(r[i]) for r in pred["rows"]] for i in range(len(pred["columns"]))]
    used = set()
    for g in g_cols:
        hit = next((j for j, p in enumerate(p_cols) if j not in used and _col_match(g, p, ordered)), None)
        if hit is None:
            return False
        used.add(hit)
    return True


def is_ordered(sql: str) -> bool:
    tree = sqlglot.parse_one(sql, read="postgres")
    return tree.args.get("order") is not None and tree.args.get("limit") is None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-retry", action="store_true", help="single attempt, no self-correction")
    ap.add_argument("--no-hints", action="store_true", help="omit profile hints and sample rows from the prompt")
    ap.add_argument("--reload", action="store_true", help="reload the sample table")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds to wait between questions")
    args = ap.parse_args()

    if not llm.is_configured():
        sys.exit(f"No API key configured for LLM_PROVIDER={llm.provider()}. Set it in backend/.env.")

    columns = ensure_table(args.reload)
    ctx = TableContext(schema=SCHEMA, table=TABLE, columns=columns)
    if not args.no_hints:
        with readonly_session(SCHEMA, timeout_ms=30000) as s:
            ctx.profile = build_profile(s, TABLE, columns)
        ctx.samples = sample_rows(SCHEMA, TABLE)

    questions = json.loads((Path(__file__).parent / "questions.json").read_text())
    if args.limit:
        questions = questions[: args.limit]

    config = {"provider": llm.provider(), "model": llm.model_name(), "retry": not args.no_retry, "hints": not args.no_hints}
    print(f"Config: {config}\n")
    results = []
    for q in questions:
        gold = run_query(SCHEMA, q["gold"])
        t0 = time.perf_counter()
        try:
            out = answer_question(ctx, q["question"], max_attempts=1 if args.no_retry else None)
            ok = out.status == "success" and results_match(gold, out.result, is_ordered(q["gold"]))
            err = out.error
        except (llm.LLMError, QueryExecutionError) as e:
            if "quota" in str(e).lower() or "rate limit" in str(e).lower():
                # Provider limits aren't model mistakes: stop and score only what actually ran.
                print(f"\nStopping early at #{q['id']}: {e}")
                break
            out, ok, err = None, False, str(e)
        secs = time.perf_counter() - t0
        results.append({
            "id": q["id"], "difficulty": q["difficulty"], "question": q["question"], "correct": ok,
            "attempts": out.attempts if out else 0, "sql": out.sql if out else None, "error": err,
            "seconds": round(secs, 2),
        })
        print(f"[{'PASS' if ok else 'FAIL'}] #{q['id']:>2} ({q['difficulty']:<6}) attempts={results[-1]['attempts']} {q['question']}")
        if not ok and out and out.sql:
            print(f"        sql: {out.sql.replace(chr(10), ' ')[:160]}")
        if args.sleep:
            time.sleep(args.sleep)

    total = len(results)
    if not total:
        sys.exit("No questions completed.")
    correct = sum(r["correct"] for r in results)
    print(f"\nExecution accuracy: {correct}/{total} = {100 * correct / total:.1f}%")
    by_diff = {}
    for d in ("easy", "medium", "hard"):
        rs = [r for r in results if r["difficulty"] == d]
        if rs:
            acc = 100 * sum(r["correct"] for r in rs) / len(rs)
            by_diff[d] = round(acc, 1)
            print(f"  {d:<6} {sum(r['correct'] for r in rs)}/{len(rs)} = {acc:.1f}%")
    fixed = sum(1 for r in results if r["correct"] and r["attempts"] > 1)
    print(f"  solved only after self-correction: {fixed}")

    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"{stamp}_{config['provider']}{'_noretry' if args.no_retry else ''}{'_nohints' if args.no_hints else ''}.json"
    path.write_text(json.dumps({
        "config": config, "accuracy": round(100 * correct / total, 1), "by_difficulty": by_diff,
        "self_corrected": fixed, "results": results,
    }, indent=2))
    print(f"\nSaved {path}")


if __name__ == "__main__":
    main()
