# Implementation Roadmap — NeuroRoute

## Phase 1: Foundation & Infrastructure

- [x] Initialize `backend/` (FastAPI, Pydantic, SQLAlchemy, LangGraph, LiteLLM) and `frontend/` (Vite + React + TS + Tailwind).
- [x] Create `backend/app/config.py` with tier model mappings (`small`, `medium`, `large`, `verifier`) and cost-per-1k-token lookup tables.
- [x] Implement SQLAlchemy models (`inference_traces`, `benchmark_runs`) and database initialization.
- [x] Verify local Ollama / LiteLLM connectivity with a health-check endpoint (`GET /health`).

## Phase 2: Complexity Estimator & Computational Nodes

- [x] Build `backend/app/core/estimator.py` combining fast heuristic signals (token length, math/code/risk keywords, domain triggers) + ultra-fast small-model classifier (<30ms).
- [x] Implement `backend/app/nodes/models.py` for Small, Medium, and Large LLM execution with accurate per-node latency and token metering.
- [x] Implement `backend/app/nodes/retriever.py` with local Qdrant/vector search over a sample technical knowledge base.
- [x] Implement `backend/app/nodes/tools.py` (safe math/Python expression evaluator) and `backend/app/nodes/verifier.py` (critic model verifying factual/logical consistency).

## Phase 3: Dynamic LangGraph Engine & Auto-Escalation

- [x] Implement `backend/app/graph/confidence.py` (re-exported from `backend/app/core/confidence.py`) calculating response confidence from verifier score, hedging detection, and structural checks.
- [x] Implement `backend/app/graph/budget.py` (re-exported from `backend/app/core/budget.py`) enforcing remaining latency/cost caps before allowing escalation hops.
- [x] Build `backend/app/graph/workflow.py` (re-exported from `backend/app/core/graph.py`) constructing dynamic pathways:
  - `easy` -> `small_llm` -> `confidence_check`
  - `moderate` -> `[rag | tool]` -> `medium_llm` -> `confidence_check`
  - `high_risk` -> `rag` -> `large_llm` -> `verifier` -> `confidence_check`
  - Escalation edge: `small_llm` (low confidence) -> `medium_llm` -> `large_llm + verifier`.
- [x] Add Phase 3 confidence, budget, and end-to-end graph tests.

## Phase 4: API Endpoints & Benchmark Suite

- [x] Implement `POST /api/v1/infer` and alias `POST /api/v1/route`.
- [x] Implement `POST /api/v1/compare` with projected default and opt-in measured baseline.
- [x] Implement `GET /api/v1/metrics`.
- [x] Implement `GET /api/v1/traces` and `GET /api/v1/traces/{trace_id}`.
- [x] Persist complete traces (node timings, escalation history, confidence breakdown, verification, baseline source) with additive DB migration.
- [x] Create a 53-prompt benchmark dataset (`15 easy`, `15 moderate`, `15 high-risk`, `8 adversarial`) and implement `POST /api/v1/benchmark/run`.
- [x] Add request-size limits, per-client rate limiting, request IDs, CORS, and structured error handling.
- [x] Add `GET /api/v1/health` alongside `GET /health`, returning `200` with `ok`/`degraded`.
- [x] Add repository, baseline, API integration, and benchmark tests.

## Phase 5: Developer Observability Dashboard

- [x] Build dark-mode React dashboard with Live Prompt Playground and preset query buttons.
- [x] Build interactive DAG Pathway Visualizer showing active/skipped/escalated nodes and per-node `ms` timings.
- [x] Build Fixed vs. Adaptive benchmark comparison charts and live trace history table.

## Phase 6: Self-Optimization & Confidence

- [x] Add `POST /api/v1/optimizer/retrain` and `GET /api/v1/optimizer/policy` with persisted `policy_state` and process-cache restore at startup.
- [x] Add `GET /api/v1/calibration` (ECE reliability curve) and planner policy consultation per complexity bucket.
- [x] Add self-consistency sampling, answer logprobs, independent verifier verdict, explicit `stop_reason`, and optional speculative escalation (default off).
- [x] Add metrics `cache_hits`, `cache_hit_rate`, `fallback_events`, `stop_reason_counts` to `GET /api/v1/metrics`.
- [x] Add optimizer/calibration/retrain API functions, hooks, Optimizer page, route, and sidebar nav.

## Phase 7: Multimodal, Tools & Retrieval Quality

- [x] Add vision (`image`) and audio (`audio`) attachment upload to `POST /api/v1/infer` and `POST /api/v1/compare`, with vision/audio nodes and mocked-provider tests.
- [x] Add calculator, web search, and sandboxed Python tool nodes with explicit-input handling.
- [x] Add persistent Qdrant (`./data/qdrant`) / numpy hashing-embedding fallback retriever with 30+ seeded KB docs, citations, and semantic cache (>0.95 similarity, excludes high_risk, `use_cache` bypass for benchmark/eval arms).
- [x] Add `used_vision`, `used_audio`, `citations`, `router_source`, `plan_source`, `observed_tier`, `stop_reason`, `cache_hit`, `self_consistency`, `speculative_extra_cost_usd` to inference traces and responses.

## Phase 8: Accuracy Scoring, Benchmark & Demo

- [x] Rewrite benchmark runner with adaptive / fixed-large / fixed-small arms, measured vs projected modes, real wall-clock + token + equivalent-price cost, per-prompt keyword/judge/combined accuracy, router-quality metrics, p50/p95 latency, calibration, ablations, and adversarial prompts.
- [x] Add `scripts/run_full_eval.py` writing `docs/RESULTS.md` + timestamped JSON; never invents numbers.
- [x] Update frontend Benchmark/Compare/Playground/Metrics pages with accuracy, p50/p95, calibration chart, cache/fallback, stop_reason, citations, and attachments.
- [x] Replace `backend/.env.example` with safe key-free defaults; add root `.gitignore`; remove `neuroroute.db` and `frontend/dist` from repo.
- [ ] Run full live measured benchmark (`python scripts/run_full_eval.py`) and record real numbers in `docs/RESULTS.md` and README — blocked: only Groq configured; large/verifier paths fall back to Groq and are untested live; do not invent numbers.

## Phase 9: Productionization & Public Deployment

- [x] Keep hosted Groq/Gemini/OpenRouter tiers as the default and make local Ollama an explicit opt-in fallback (`OLLAMA_API_BASE` + `OLLAMA_FALLBACK_MODELS`).
- [x] Add `DATABASE_URL` PostgreSQL/Neon support with `asyncpg`, URL alias normalisation, and automatic TLS for Neon hosts.
- [x] Seed 30-50 realistic, clearly-labelled demo telemetry rows on first boot when the database is empty.
- [x] Add `slowapi` at 12 requests/minute per IP on `/infer`, `/route`, and `/compare`; keep the broader process guard configurable.
- [x] Read CORS origins from `FRONTEND_URL` (comma-separated) with local fallback.
- [x] Add production Dockerfile, slim requirements, Vercel SPA config, deployment guide, and safe `.env.example`.
- [x] Rewrite README for public/recruiter use with badges, architecture, setup, env table, curl examples, and screenshot placeholders.
- [ ] Create the public GitHub repository, push `main`, deploy Neon + Railway + Vercel, and replace the live-demo placeholders.
