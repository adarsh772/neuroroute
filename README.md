# NeuroRoute

**A multi-tier AI inference gateway and observability dashboard that builds the cheapest sufficient execution pathway for every request — then learns from measured outcomes.**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-neuroroute--rose.vercel.app-5eead4?style=for-the-badge)](https://neuroroute-rose.vercel.app)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=0b1020)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-strict-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-4169E1?logo=postgresql&logoColor=white)](https://neon.tech/)
[![LangGraph](https://img.shields.io/badge/LangGraph-routing-1C3C3C)](https://langchain-ai.github.io/langgraph/)
[![LiteLLM](https://img.shields.io/badge/LiteLLM-multi--provider-111827)](https://docs.litellm.ai/)

> **Live demo:** https://neuroroute-rose.vercel.app  
> **Backend health:** https://api-production-109cffc5.up.railway.app/health  
> **Source:** https://github.com/adarsh772/neuroroute

![Dashboard preview](docs/assets/dashboard-placeholder.svg)
![Playground preview](docs/assets/playground-placeholder.svg)

## What it does

Most applications send every prompt to the same large model. NeuroRoute first
estimates complexity and modality, plans a pathway, retrieves evidence, calls
tools when needed, picks a model tier, verifies high-risk answers, and escalates
only when confidence fails. A contextual-bandit optimizer turns real traces into
a versioned routing policy with rollback.

The result is a production-shaped inference gateway with:

- **Cost without quality collapse** — the latest measured quick run saved
  **51.83%** in equivalent list cost while retaining **94.49%** of fixed-large
  accuracy (15 prompts; auto-synced from the JSON below).
- **Safety where it matters** — high-risk prompts keep retrieval + verification
  and cannot be downgraded by the optimizer.
- **Evidence, not vibes** — every headline number is copied from a timestamped
  JSON produced by `scripts/run_full_eval.py`, never typed by hand.
- **A dashboard visitors can explore immediately** — first boot seeds 42
  clearly-labelled demo telemetry rows when the database is empty.

## Architecture

```mermaid
flowchart LR
    A[Prompt / image / audio] --> B[Estimator<br/>heuristic + kNN + LLM tiebreak]
    B --> C[Planner<br/>static policy or bandit]
    C --> D{Vision / Audio?}
    D -->|yes| E[Vision / Audio node]
    D -->|no| F{Needs RAG?}
    E --> F
    F -->|yes| G[Retriever<br/>Qdrant or numpy fallback]
    F -->|no| H{Needs tool?}
    G --> H
    H -->|yes| I[Tool node<br/>calculator / search / sandbox]
    H -->|no| J[LLM tier<br/>small / medium / large]
    I --> J
    J --> K{High-risk or<br/>verifier required?}
    K -->|yes| L[Verifier<br/>different model family]
    K -->|no| M[Confidence gate]
    L --> M
    M --> N{Passed?}
    N -->|no, budget left| O[Escalation gate]
    O --> J
    N -->|yes / budget exhausted| P[Finalize + persist trace]
```

### Stack and responsibilities

| Layer | Technology | Responsibility |
| --- | --- | --- |
| API | **FastAPI + Pydantic v2** | Versioned `/api/v1` contract, structured errors, CORS, slowapi rate limiting |
| Routing | **LangGraph** | Stateful DAG: estimator → retriever/tool → tiered LLM → verifier → confidence → escalate/finalize |
| Providers | **LiteLLM** | Groq, Gemini, OpenRouter tiers with ordered fallbacks and retry/backoff |
| Intelligence | **kNN + heuristics + contextual bandit** | Complexity/modality estimate, Thompson-sampled tier arm, policy versioning + rollback |
| Telemetry | **PostgreSQL (Neon) + SQLAlchemy async** | Per-request traces, node timings, costs, latency, confidence, benchmark runs, policy state |
| Dashboard | **React + TypeScript + Tailwind + Recharts** | Playground, compare, metrics/Pareto, traces, benchmark, optimizer curve |
| Deploy | **Railway + Vercel** | Dockerized API on Railway, static Vite dashboard on Vercel |

### Request lifecycle

1. **Estimate** complexity (`easy` / `moderate` / `high_risk`) and needs
   (`rag`, `tools`, `vision`, `audio`, `verifier`).
2. **Plan** a pathway from the active policy; high-risk requests are pinned to
   the safe pathway.
3. **Retrieve / call tools** only when the estimator says they are needed.
4. **Execute** the selected tier with fallbacks and a hard latency budget.
5. **Verify** high-risk or low-confidence answers with a different model family.
6. **Gate** confidence; escalate within budget only when needed.
7. **Persist** the full trace and feed the outcome back to the optimizer.

## Results (auto-synced from real JSON)

<!-- RESULTS:START -->
**Measured benchmark** · 15 prompts · mode **measured** · generated 2026-12-07T07:07:10.978622+00:00

| Metric | Adaptive | Fixed-large | Fixed-small |
| --- | ---: | ---: | ---: |
| Accuracy (%) | 83.89 | 88.78 | 75.56 |
| Avg latency (ms) | 13333.10 | 11596.82 | — |
| Total equivalent cost (USD) | 0.005720 | 0.011875 | — |

- Cost savings: **51.83%** · latency savings: **-14.97%** · accuracy retention: **94.49%**
- Router accuracy: **93.33%** · escalation rate: **0.00%** · cache hit rate: **0.00%**
- Models: small `gemini/gemini-3.5-flash-lite` · medium `openrouter/mistralai/mistral-small-3.2-24b-instruct` · large `openrouter/deepseek/deepseek-chat` · verifier `openrouter/qwen/qwen-2.5-72b-instruct`
- Source: `backend\eval_results\results-20261207T071626Z.json`
<!-- RESULTS:END -->

Full methodology, per-category tables, ablations, and limitations live in
[`docs/RESULTS.md`](docs/RESULTS.md). The Optimizer page reads
`GET /api/v1/optimizer/curve`; the Metrics page reads the latest measured JSON
for the Pareto scatter.

## Quick start (local)

### 1. Prerequisites

- Python 3.10+
- Node.js 20+ and `npm`
- One or more hosted provider keys: **Groq**, **Google Gemini**, **OpenRouter**
- Optional: a Neon/Postgres URL; Ollama is optional and never required

### 2. Configure environment

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
```

Edit `backend/.env`:

| Variable | Required | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | one of three | small/medium tiers + audio transcription |
| `GEMINI_API_KEY` | one of three | large tier, vision, cloud fallback |
| `OPENROUTER_API_KEY` | one of three | medium/large/verifier + cross-family fallback |
| `DATABASE_URL` | no | SQLite locally; Neon/Postgres in production |
| `FRONTEND_URL` | production | exact Vercel origin for CORS |
| `TAVILY_API_KEY` | no | live web search |
| `SEED_DEMO_DATA` | no | default `true`, seeds 42 demo traces on an empty DB |
| `INFERENCE_RATE_LIMIT` | no | default `12/minute` on `/infer`, `/route`, `/compare` |
| `OLLAMA_API_BASE` | no | optional local fallback, disabled when empty |
| `OLLAMA_FALLBACK_MODELS` | no | comma-separated local fallback model IDs |

Edit `frontend/.env.local`:

```dotenv
VITE_API_URL=http://localhost:8000/api/v1
```

Never commit `backend/.env` or `frontend/.env.local`. The startup banner prints
only key presence, e.g. `groq=yes gemini=yes openrouter=yes tavily=no`.

### 3. Start the backend

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000/docs` for the generated API reference. The first
boot creates the schema and seeds demo telemetry only when the table is empty.

### 4. Start the dashboard

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173`. Try:

- **Playground → Run demo** for five canned pathways (easy, RAG, calculator,
  high-risk + verifier, image).
- **Compare → Run fixed vs adaptive** for a measured/projected cost and latency
  comparison with winner badges.
- **Optimizer** for the learning curve, arm statistics, retrain, and rollback.
- **Metrics** for the Pareto scatter and calibration.

### 5. Verify providers

```powershell
python scripts/check_models.py --live
```

This prints each tier, provider, model family, fallback chain, and a tiny live
ping. It never prints a key. The verifier must be a different family from the
answerer; the script flags a same-family verifier.

## API examples

```powershell
# Health (includes DB + provider key presence, never key values)
curl.exe http://localhost:8000/health

# Adaptive inference
curl.exe -X POST http://localhost:8000/api/v1/infer `
  -H "Content-Type: application/json" `
  -d "{\"prompt\":\"Explain the CAP theorem with an example.\"}"

# Fixed-large vs adaptive comparison
curl.exe -X POST http://localhost:8000/api/v1/compare `
  -H "Content-Type: application/json" `
  -d "{\"prompt\":\"What is the capital of France?\",\"baseline_mode\":\"projected\"}"

# Recent traces and aggregate metrics
curl.exe "http://localhost:8000/api/v1/traces?limit=5"
curl.exe http://localhost:8000/api/v1/metrics

# Active optimizer policy and rollback
curl.exe http://localhost:8000/api/v1/optimizer/policy
curl.exe -X POST http://localhost:8000/api/v1/optimizer/rollback `
  -H "Content-Type: application/json" -d "{\"version\":1}"
```

The inference gateway is limited to **12 requests/minute per client IP** via
`slowapi`; the broader process guard remains configurable with
`RATE_LIMIT_REQUESTS`.

## Evidence workflow

Every number in the results block comes from a real run:

```powershell
# Quick measured evaluation (15 prompts)
python scripts/run_full_eval.py --quick --mode measured

# Full 53-prompt suite, resumable and globally paced
python scripts/run_full_eval.py --full --mode measured --resume --min-interval 1.0

# Refresh README/docs from the newest non-partial JSON
python scripts/sync_readme_results.py
```

A quota-blocked full run leaves a labelled partial JSON; it never fabricates the
remaining prompts. See [`docs/RESULTS.md`](docs/RESULTS.md) for the schema,
ablations, calibration, and limitations.

## Production deployment

The free-tier path is documented end-to-end in
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md):

1. **Neon** — create Postgres and copy the `sslmode=require` URL.
2. **Railway** — deploy `backend/Dockerfile`, set `DATABASE_URL`, provider keys,
   and `FRONTEND_URL`; health check `/health`.
3. **Vercel** — deploy `frontend/`, set `VITE_API_URL` to the Railway URL, then
   update `FRONTEND_URL` on Railway to the final Vercel URL.

```powershell
# Backend image can be built locally too
docker build -t neuroroute-api .\backend
docker run --rm -p 8000:8000 --env-file .\backend\.env neuroroute-api
```

Database notes:

- `DATABASE_URL` accepts `postgres://`, `postgresql://`, or an explicit
  `postgresql+asyncpg://` URL.
- Neon TLS is enabled automatically for `*.neon.tech`; `sslmode=require` and
  `channel_binding` are normalised for `asyncpg`.
- Local SQLite remains the default when `DATABASE_URL` is unset.

## Verification

```powershell
cd backend
python -m pytest -q

cd ..\frontend
npm.cmd run typecheck
npm.cmd run test:run
npm.cmd run build

cd ..
python scripts/prepare_submission.py --check
```

The backend suite is hermetic: an autouse fixture clears provider keys and
blocks real LiteLLM calls, so it never spends quota. The submission packager
scans the staged tree for secrets (`gsk_`, `AIza`, `AQ.`, `sk-or-`, `tvly-`,
`sk-`) and stray `.env` / database / build artefacts.

<!-- TESTS:START -->
Backend: **263 passed**, 0 skipped · Frontend: **10 passed** (passed) · synced 2026-12-07T13:37:36Z
<!-- TESTS:END -->

## Project layout

```text
backend/
  app/
    api/          FastAPI routes, middleware, structured errors
    benchmark/    measured evaluation runner + scoring
    core/         optimizer, confidence, budget, embeddings, limits
    db/           async SQLAlchemy engine, models, repository, demo seed
    graph/        LangGraph workflow, state, telemetry
    nodes/        estimator, retrieval, tools, tiered LLMs, verifier
    services/     inference orchestration + persistence
  tests/          hermetic pytest suite
frontend/
  src/            React dashboard (Playground, Compare, Metrics, Traces, Optimizer)
  public/demo/    sample image for the demo runner
scripts/          model check, KB seed, full eval, optimizer curve, sync, packager
docs/             PRD, architecture, API, database, design, results, security, demo, deployment
```

## Notes and limitations

- The demo seed writes synthetic rows labelled `plan_source="seed"`; real
  requests use `plan_source="static"` or `plan_source="policy_bandit"`.
- The reported cost is **equivalent list price**; actual billed cost on free
  tiers is $0.
- The full 53-prompt measured run can be blocked by provider free-tier quotas.
  In that case the quick measured run is the source of the headline numbers and
  the limitation is stated in `docs/RESULTS.md`.
- Local Ollama is an optional fallback only. Hosted providers are the default
  and are what the measured results use.
