# QueryMind: AI data analyst powered by SQL

![QueryMind insights view](docs/screenshots/04_insights.jpg)

> 📄 A full project write-up with architecture, security design and evaluation results is in [docs/QueryMind_Project_Overview.pdf](docs/QueryMind_Project_Overview.pdf).

Upload a CSV or Excel file and QueryMind will:

1. **Turn it into a real PostgreSQL table.** Column types (numbers, currency, dates, booleans, codes) are detected automatically.
2. **Profile it**: missing values, duplicates, distributions, top values. Every statistic is computed in SQL.
3. **Generate insights automatically**: trends, top categories, rates, outliers, correlations. Each one shows the SQL query behind it.
4. **Answer questions in plain English.** The question becomes SQL, which is validated, run read-only, and returned as a chart, a table and a one-line answer. Follow-up questions keep context.

> Design principle: **numbers come from SQL, words come from the LLM.** Insights are computed by generated SQL. The LLM only phrases summaries of results it has been given, so it can't hallucinate figures.

## Architecture

```
┌──────────── Next.js 16 (React 19, Tailwind, Recharts) ────────────┐
│ Upload · Insights · Ask AI · SQL editor · Profile · Data · History │
└──────────────────────────────┬─────────────────────────────────────┘
                               │ REST + JWT
┌──────────────────────────────▼─────────────────────────────────────┐
│ FastAPI                                                             │
│  ingestion ─ pandas type inference → CREATE TABLE → COPY            │
│  profiler  ─ 1 aggregate pass + batched UNION ALL (histograms, top) │
│  insights  ─ window functions, FILTER, CORR, PERCENTILE_CONT        │
│  nl2sql    ─ schema-grounded prompt → JSON {sql, explanation}       │
│              ↳ sql_guard (AST check) → executor → self-correct loop │
│  llm       ─ provider-agnostic: Gemini | Claude | Groq              │
└──────────────────────────────┬─────────────────────────────────────┘
                               │
┌──────────────────────────────▼─────────────────────────────────────┐
│ PostgreSQL (Neon)                                                   │
│  public: users · datasets · query_logs                              │
│  u{user_id}: one table per uploaded file (per-user schema)          │
└─────────────────────────────────────────────────────────────────────┘
```

### Query safety (defense in depth)
| Layer | What it does |
|---|---|
| `sql_guard.py` | Parses SQL into an AST with **sqlglot** (not regex). It allows only a single `SELECT`/`WITH`/set operation, rejects `INSERT/UPDATE/DELETE/DDL/SELECT INTO/FOR UPDATE`, blocks `pg_*` and other dangerous functions, and allows only the dataset's own tables. |
| `executor.py` | Every query runs in a `READ ONLY` transaction with `statement_timeout` and `search_path` locked to the user's schema, using `SET LOCAL` so nothing leaks through the connection pooler. |
| Multi-tenancy | Each user's uploads live in a separate Postgres schema (`u42.sales`). |

### Text-to-SQL pipeline
1. **Schema grounding:** DDL plus per-column hints from the profile (distinct values, ranges, null %) and sample rows.
2. **Conversation memory:** the last 3 successful question/SQL pairs are included, so "now only for Mumbai" works.
3. **Self-correction:** if validation or execution fails, the error is sent back to the model (up to 3 attempts).
4. **Auto chart:** the result shape decides the chart (date → line, few categories → pie, categories → bar, 2 numerics → scatter, single value → KPI).
5. Every question is logged with its status, attempts, latency and 👍/👎 feedback. `/api/stats` reports success rate and average attempts with SQL aggregates.

## Evaluation benchmark

`backend/eval/` contains a **25-question text-to-SQL benchmark** (easy/medium/hard) over a generated e-commerce dataset. Each question has hand-written gold SQL. The metric is **execution accuracy**: both queries are run and their *results* compared (order-aware only when the gold query is ordered; extra columns are allowed).

```bash
cd backend
python eval/run_eval.py              # full pipeline
python eval/run_eval.py --no-retry   # ablation: no self-correction
python eval/run_eval.py --no-hints   # ablation: bare schema, no profile hints
python eval/run_eval.py --sleep 5    # pace requests for free-tier rate limits
```

Results are saved to `backend/eval/results/` with accuracy by difficulty and the number of questions solved only through self-correction.

**Results (gemini-3.5-flash-lite):**

| Run | Easy | Medium | Hard | Overall |
|---|---|---|---|---|
| Baseline | 5/6 | 10/10 | 5/9 | 80% |
| + prompt rules ("how many" → count, "which is most" → one row), fairer month grading | 6/6 | 10/10 | 8/9 | **96%** |
| Same, self-correction off | 6/6 | 10/10 | 8/9 | 96% |

The prompt rules were written after seeing failures on these same questions, so 96% is an in-sample number. A held-out set is the next step. On this benchmark self-correction made no measurable difference: it repaired one window-function query in both full runs, but the model got that query right first time in the ablation run.

`python eval/check_queries.py` needs no LLM. It runs every gold query and every insight query (including the SQL shown to users) against the database and fails if any of them errors.

## Running locally

**Requirements:** Python 3.11+, Node 20+, a PostgreSQL database (a free [Neon](https://neon.tech) project works), and optionally an LLM API key. Upload, profiling and auto-insights work without one.

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # then fill in DATABASE_URL, SECRET_KEY, an LLM key
uvicorn app.main:app --reload     # http://localhost:8000/docs

# Frontend (new terminal)
cd frontend
npm install
npm run dev                       # http://localhost:3000
```

Try it with `sample_data/ecommerce_orders.csv` (3,191 orders, regenerate with `python backend/eval/make_sample_data.py`).

### LLM providers
Set `LLM_PROVIDER` in `backend/.env`:

| Provider | Key | Notes |
|---|---|---|
| `gemini` (default) | `GEMINI_API_KEY` | Free tier, but limited daily requests per model. Lite models have more headroom. |
| `groq` | `GROQ_API_KEY` | Free tier, very fast open-source models. |
| `claude` | `ANTHROPIC_API_KEY` | Paid, strongest SQL quality. Uses the official `anthropic` SDK. |

### Tests
```bash
cd backend && pytest        # SQL guard (attack cases), type inference, chart selection
cd frontend && npx tsc --noEmit && npx eslint src
```

## API overview
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login` | JWT auth |
| POST | `/api/datasets` | Upload CSV/XLSX → table, profile, insights |
| GET | `/api/datasets`, `/api/datasets/{id}` | List / detail (columns, profile, insights) |
| GET | `/api/datasets/{id}/rows` | Paginated preview |
| POST | `/api/datasets/{id}/summary` | LLM executive summary of the insights (cached) |
| POST | `/api/datasets/{id}/ask` | Natural language → SQL → result + chart + answer |
| POST | `/api/datasets/{id}/sql` | Run your own (guarded) SQL |
| GET | `/api/datasets/{id}/history` | Query log |
| POST | `/api/queries/{id}/feedback` | 👍 / 👎 |
| GET | `/api/stats` | Usage analytics |

## Tech stack
**Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4, [Aceternity UI](https://ui.aceternity.com) (vendored in `src/components/ui`) + Motion, Recharts, lucide-react
**Backend:** FastAPI, SQLAlchemy 2, psycopg 3 (COPY bulk load), pandas, sqlglot, PyJWT, bcrypt
**Database:** PostgreSQL (Neon), with per-user schemas and JSONB for profiles and insights
**AI:** provider-agnostic layer (Gemini REST, Groq REST, Anthropic SDK)
