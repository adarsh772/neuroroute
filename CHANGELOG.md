# Changelog — NeuroRoute

All notable changes to NeuroRoute will be documented in this file following Semantic Versioning.

## [Unreleased]

### Added
- Phase 6: Self-optimization and confidence — `POST /api/v1/optimizer/retrain` and `GET /api/v1/optimizer/policy` with persisted `policy_state` and process-cache restore at startup; `GET /api/v1/calibration` ECE curve; planner policy consultation per complexity bucket; self-consistency sampling, answer logprobs, independent verifier verdict, explicit `stop_reason`, and optional speculative escalation (default off); metrics `cache_hits`, `cache_hit_rate`, `fallback_events`, `stop_reason_counts` on `GET /api/v1/metrics`; frontend Optimizer page, route, and sidebar nav.
- Phase 7: Multimodal, tools, and retrieval — vision (`image`) and audio (`audio`) attachment upload on `/infer` and `/compare`; vision/audio nodes; calculator, web search, and sandboxed Python tool nodes; persistent Qdrant (`./data/qdrant`) / numpy hashing-embedding fallback retriever with 30+ seeded KB docs, citations, and semantic cache (>0.95 similarity, excludes high_risk, `use_cache=False` for benchmark/eval arms); new trace/response fields (`used_vision`, `used_audio`, `citations`, `router_source`, `plan_source`, `observed_tier`, `stop_reason`, `cache_hit`, `self_consistency`, `speculative_extra_cost_usd`).
- Phase 8: Accuracy scoring, benchmark, demo — rewritten benchmark runner with adaptive / fixed-large / fixed-small arms, measured vs projected modes, real wall-clock + token + equivalent-price cost, per-prompt keyword/judge/combined accuracy, router-quality metrics, p50/p95 latency, calibration, ablations, and adversarial prompts; `scripts/run_full_eval.py` writes `docs/RESULTS.md` + timestamped JSON and never invents numbers; frontend Benchmark/Compare/Playground/Metrics pages updated with accuracy, p50/p95, calibration chart, cache/fallback, stop_reason, citations, and attachments; safe key-free `backend/.env.example`; root `.gitignore` excluding `neuroroute.db` and `frontend/dist`.
- Phase 9 productionization — Neon/Postgres via `DATABASE_URL` with `asyncpg` and automatic `sslmode`/Neon TLS normalisation; empty-database startup seed of 42 labelled demo traces; `slowapi` limit of 12/minute per IP on `/infer`, `/route`, and `/compare`; CORS driven by `FRONTEND_URL`; cloud-first tiers with Ollama as an explicit opt-in fallback; Railway Dockerfile, slim `requirements-prod.txt`, Vercel `vercel.json`, and a Neon + Railway + Vercel deployment guide; recruiter-ready README with badges, architecture, env table, curl examples, and honest screenshot placeholders.
- Public deployment — GitHub `adarsh772/neuroroute`; Neon Postgres `neuroroute` in `aws-us-east-2` seeded with 42 demo traces; Railway Docker service `api` at `https://api-production-109cffc5.up.railway.app`; Vercel dashboard at `https://neuroroute-rose.vercel.app`; CORS wired to the Vercel origin and `VITE_API_URL` baked into the production bundle.

### Fixed
- **LLM provider failures**: Root-caused the all-tier `empty_response` / `model_failure` runs to (a) an invalid local `GROQ_API_KEY`, (b) Gemini 3.x rejecting the shared `temperature` parameter, and (c) OpenRouter IDs missing their required `openrouter/` provider prefix. The gateway now enables `litellm.drop_params`, keeps the provider prefix on every OpenRouter candidate, and falls back across healthy providers.
- **Slim production image**: the container imports failed with `SQLAlchemy asyncio requires greenlet`; both requirements files now install `sqlalchemy[asyncio]` plus `greenlet`. Documented in `docs/TROUBLESHOOTING.md`.
- **Source seed data**: `kb_seed.jsonl` and `router_seed.jsonl` were excluded from Git/Docker by a broad `data/` ignore rule. They now live in `backend/app/seeds/`, are tracked, and are set via `KB_SEED_PATH` / `KNN_SEED_PATH`; the Railway log no longer reports a missing router seed.
- **Provider error visibility**: `ModelCallError` now carries per-candidate `candidate_errors`, and every LLM timing record stores `error_type`, `provider_error`, `attempted_models`, and `fallback_errors` (including when a fallback ultimately succeeds). Node failures log with a stack trace.
- **Degraded telemetry**: trace `degradation_reasons` are deduplicated in first-seen order, so `empty_response, model_failure` is no longer listed twice.
- **Budgets**: implicit defaults raised to 15 s (simple), 20 s (medium), and 30 s (complex/high-risk), with `MAX_LATENCY_MS=15000`; explicit request budgets remain unchanged. The `/infer` default-budget readout now shows `15.00 s` instead of `3.00 s`.
- **Small-tier prompt**: asks for at least one complete sentence, so short factual answers clear the `min_answer_chars` structural check instead of escalating unnecessarily.
- **Frontend date filters**: `START` and `END` labels on `/traces` (and the metrics time window) render in a `flex flex-col gap-1.5` stack above their `datetime-local` inputs instead of overlapping the input border.
- Routing/model fallback: exhausted every tier fallback before raising `model_failure`, and treat empty or zero-token generations as failed LLM calls.
- RAG quality: raised the default `KB_SCORE_THRESHOLD` to `0.55` so irrelevant `neuroroute-kb` chunks are discarded; citation snippets are trimmed at word boundaries.
- Degraded telemetry: empty answers short-circuit the verifier and confidence aggregation with zero structural/grounding/confidence scores, `ungrounded` citations, and a `skipped` verifier status that matches the pathway graph.
- Health: resolve `OLLAMA_BASE_URL`/`OLLAMA_API_BASE` safely (default `http://localhost:11434`), report configured-but-unreachable Ollama as degraded, and keep disabled optional providers healthy; removed the duplicate Refresh button and fixed model pluralization/status icons.
- Optimizer: activation is bound to backend active-policy state and empty policy responses now expose the configured `min_samples` instead of `minimum — traces`.
- Benchmark: reconciled the dashboard with the true 53-prompt backend suite (15 easy / 15 moderate / 15 high-risk / 8 adversarial), added the adversarial category, and redirect `/bechmark` to `/benchmark`.
- Formatting/layout: fixed-decimal currency formatting below `$0.01` (no scientific notation), responsive trace filters and table scrolling, and consistent Playground node-record counts.

### Changed
- `/compare` and the benchmark default to measured mode; `/infer` keeps projected baseline by default.
- Local `.env` now points the hosted tiers at live-verified models (`gemini/gemini-3.5-flash-lite` for small; OpenRouter Mistral/Llama/DeepSeek/Qwen for medium/large/verifier) because the bundled Groq key is invalid and Gemini 3.5 Flash is daily-quota limited. The provider-agnostic fallback chain remains the durable fix.
- Backend test suite 263 passed; frontend `typecheck`, `test:run`, and production build pass.

### Verification
- `cd backend; python -m pytest -q` → 263 passed
- `cd frontend; npm.cmd run typecheck` → passed
- `cd frontend; npm.cmd run test:run` → 10 passed
- `cd frontend; npm.cmd run build` → passed
- `python scripts/prepare_submission.py --check` → OK (no secrets or stray artefacts)
- Temporary SQLite startup smoke test → schema created, 42 demo traces seeded, `/api/v1/metrics` and `/api/v1/traces` returned `200`
- Live `POST /api/v1/infer` with `"What is the capital of France?"` → `200`, answer `"The capital of France is Paris."`, `small` tier, `gemini/gemini-3.5-flash-lite`, `115` tokens, confidence `0.90`, `degraded=false`, `degradation_reasons=[]`, `stop_reason=confidence_met`, `0` escalations.
- Production `GET https://api-production-109cffc5.up.railway.app/health` → `200`, database reachable, required hosted models present; Neon held the 42 seeded demo traces.
- Production dashboard `https://neuroroute-rose.vercel.app` → `200`; the built JS bundle contains the Railway API origin; `GET /health` with `Origin: https://neuroroute-rose.vercel.app` returned the matching CORS header.
- Production `POST /api/v1/infer` on the final image → `200`, `"The capital of France is Paris."`, `small` / `gemini/gemini-3.5-flash-lite`, `910 ms`, `router_source=knn`, `degraded=false`.
- Production rate limit burst: thirteen consecutive `/api/v1/infer` calls returned `200` for the first twelve and `429` on the thirteenth with `retry-after: 60` and `{"limit":"12 per 1 minute"}`.
- Headline results remain the 15-prompt measured quick run; the full 53-prompt suite is still partial and is not presented as complete.

## [0.1.0] - 2026-12-04

### Added

- Initial 15-file architecture, PRD, API, Database, Design, and OpenCode `AGENTS.md` specifications.
## Phase 1 - 2026-12-05

### Added
- Scaffolded backend/app/ with main.py, config.py, schemas/trace.py, db/session.py, db/models.py, and __init__.py files
- Created backend/.env.example with model tier mappings and per-1k-token pricing tables
- Created backend/requirements.txt with FastAPI, SQLAlchemy, LiteLLM, and aiohttp dependencies
- Implemented GET /health endpoint checking SQLite DB connectivity and Ollama reachability
- Updated docs/PLAN.md Phase 1 checkboxes to [x]

### Changed
- config.py defines MODEL_TIERS dict (small, medium, large, verifier) with env-backed model names
- config.py defines PRICING_TABLE dict with per-tier input/output prices (no hardcoded model names elsewhere)
- db/models.py implements InferenceTrace and BenchmarkRun SQLAlchemy models matching DATABASE.md schema
- Trace schemas include complexity tier, scoring, cost, and latency tracking fields

## Phase 2 - 2026-12-05

### Added
- Rebuilt the minimal Phase 1 contract: `config.py`, `schemas/trace.py`, `db/models.py`, `db/session.py`, `main.py`, package `__init__.py` files, `requirements.txt`, `.env.example`, and `pytest.ini`
- Added `NodeTiming`, `Budget`, `InferenceTraceRecord`, and the shared `NeuroRouteState` with additive `node_timings`
- Implemented `app/core/estimator.py` with heuristic-first complexity/risk/modality scoring and a timeout-bounded small-model tie-breaker
- Implemented `app/nodes/models.py` as the LiteLLM gateway with per-tier model resolution, token metering, cost calculation, retries, and Small/Medium/Large node wrappers
- Implemented `app/nodes/retriever.py` with lazy Qdrant + sentence-transformers retrieval over a 12-document sample knowledge base, prompt-injection-safe XML context formatting, and graceful degradation
- Implemented `app/nodes/tools.py` with an AST-based safe calculator, expression extraction, a tool registry, and error/skip telemetry; no `eval`/`exec`
- Implemented `app/nodes/verifier.py` with strict JSON parsing, prompt-injection-resistant delimiters, raw verifier score/verdict output, and uncertain fallbacks
- Added `app/estimator.py` compatibility re-export for the core estimator
- Added 112 unit tests covering config/DB schemas, estimator, model gateway, retriever, tools, and verifier with mocked LiteLLM/Qdrant/embeddings

### Changed
- Estimator uses heuristic-first routing and only calls the small model for ambiguous prompts, preserving the sub-30ms path for simple queries
- Verifier returns raw `verifier_score` and `verdict`; final confidence and escalation remain Phase 3 responsibilities
- Fixed duplicate SQLite index definitions so `Base.metadata.create_all` works cleanly
- Updated `docs/PLAN.md` Phase 2 checkboxes to `[x]`

### Verification
- `cd backend && python -m pytest -q` → 112 passed
- SQLite metadata creation and database ping verified in-memory

## Phase 3 - 2026-12-05

### Added
- Added canonical Phase 3 orchestration package under `app/graph/` with thin compatibility re-exports in `app/core/confidence.py`, `app/core/budget.py`, and `app/core/graph.py`
- Extended `NeuroRouteState` with `target_tier`, confidence/escalation state, budget decisions, degradation reasons, and `used_rag`/`used_verifier` flags
- Implemented confidence scoring with verifier weighting, structural answer checks, hedging penalties, RAG/tool grounding bonuses, verifier-failure caps, and unsupported-modality caps
- Implemented budget-gated escalation using projected tier latency, output tokens, and verifier overhead before allowing a hop
- Added planner, escalation-gate, finalizer, telemetry aggregation, and traced-node wrappers
- Compiled a single reusable `StateGraph` with conditional routing for easy, augmented, high-risk, escalation, forced-pathway, and unsupported-modality requests
- Added `test_confidence.py`, `test_budget.py`, and `test_graph.py`
- Pinned `langgraph==1.2.25` after validating the installed graph API

### Changed
- Escalation is monotonic (`small` -> `medium` -> `large`), capped by `MAX_ESCALATIONS`, and reuses retrieved context/tool results instead of re-running augmentation
- The verifier runs only when required or after escalation to `large`
- Unsupported image/audio requests finalize with a clear degraded response without calling a text model
- Baseline cost and latency remain `0.0` until Phase 4 computes fixed-pathway comparisons
- Updated `docs/PLAN.md` Phase 3 checkboxes to `[x]` and documented new Phase 3 environment settings

### Verification
- `cd backend && python -m pytest -q` → 142 passed

## Phase 4 - 2026-12-05

### Added
- Added `POST /api/v1/infer` with `POST /api/v1/route` as an alias, plus
  `POST /api/v1/compare`, `GET /api/v1/metrics`, `GET /api/v1/traces`,
  `GET /api/v1/traces/{trace_id}`, `POST /api/v1/benchmark/run`, and
  `GET /api/v1/health`.
- Added `app/services/inference.py` to execute the compiled graph, map state to
  a full trace record, compute baselines, and persist every completed run.
- Added `app/core/metrics.py` with projected large-tier baselines (default),
  opt-in measured baselines, TTL caching, and adaptive-vs-fixed savings math.
- Added `app/db/repository.py` with async trace creation, filtering, aggregate
  metrics, baseline updates, and benchmark-run persistence.
- Added a 15-prompt benchmark dataset (5 easy / 5 moderate / 5 high-risk) and a
  sequential benchmark runner using confidence-pass/non-degraded accuracy
  retention as the documented proxy.
- Added request-ID, body-size, and per-client rate-limit middleware plus a
  structured `{"error": {...}}` envelope for all handled errors.
- Added `httpx` to `backend/requirements.txt` for `AsyncClient` API tests.

### Changed
- Expanded `inference_traces` with `request_id`, `node_timings`,
  `escalation_count`, `escalation_history`, `confidence_passed`,
  `confidence_breakdown`, `verification`, `degraded`, `degradation_reasons`,
  `response_tier`, and `baseline_source`; `init_db()` applies an idempotent
  additive migration for existing SQLite databases.
- `finalize_node` now populates projected baseline cost and latency.
- `/infer` and `/metrics` never trigger a baseline model call; measured
  baselines are explicit opt-in only.
- Health endpoints return `200` with `"status": "ok" | "degraded"`.
- Trace IDs and persisted request IDs use one UUID per completed run.
- Updated `docs/API.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`,
  `docs/TESTING.md`, `docs/SECURITY.md`, `docs/PLAN.md`, and
  `backend/.env.example`.

### Verification
- `cd backend && python -m pytest -q` → 161 passed
- `python -m pip check` → no broken requirements

## Phase 5 - 2026-12-05

### Added
- Added the Vite + React + TypeScript + Tailwind v4 dashboard under `frontend/`
  with the dark palette from `docs/DESIGN.md`.
- Added typed API modules for `/infer`, `/compare`, `/metrics`, `/traces`,
  `/traces/{id}`, `/benchmark/run`, and `/health`, including the structured
  `{"error": {...}}` envelope, request IDs, timeouts, and benchmark timeout.
- Added the inference playground and adaptive-vs-fixed comparison workbench with
  prompt presets, budget overrides, force-pathway presets, result summaries,
  node timing breakdowns, confidence/verifier panels, and escalation history.
- Added the KPI overview, savings overview, tier distribution chart, system
  health page, paginated trace explorer with URL filters and detail drawer, and
  the 15-prompt benchmark runner with subset selection and session-persisted
  latest result.
- Added Vitest tests for formatting, pathway aggregation, and API error parsing.

### Changed
- Added `frontend/.env.example`, Vite/Tailwind configuration, strict TypeScript
  configuration, and a dark-mode design system built on reusable primitives.
- Updated `README.md` quick-start commands and `docs/PLAN.md` Phase 5 checkboxes.

### Verification
- `cd frontend && npm.cmd run typecheck` -> passed
- `cd frontend && npm.cmd run test:run` -> 9 passed
- `cd frontend && npm.cmd run build` -> passed

## Inference Reliability Fixes - 2026-12-06

### Fixed
- Small/medium/large gateway calls now share one hard per-node deadline derived
  from the remaining `latency_budget`, including provider-guard acquisition,
  retries, and fallback candidates.
- Provider calls run on a private event loop in a worker thread so LiteLLM
  initialization/cleanup cannot block the main event loop past the deadline.
- LiteLLM is warmed during startup, and the small primary is probed once so an
  invalid API key does not consume the first request's budget.
- Auth/rate-limit failures place a provider in a short cooldown and route to the
  next healthy provider; failed tiers can use remaining budget for recovery
  escalation instead of finalizing as degraded immediately.
- Updated retired Gemini slugs to active `gemini-3.5-flash-lite` /
  `gemini-3.5-flash` models and removed the OpenRouter `:free` slug.
- Degraded runs no longer claim “The first pathway passed the confidence gate”
  or show misleading `saved $X (100%)` savings; both result and compare views
  show a degraded/N/A state.
- `/health` reports missing models only for Ollama and no longer labels hosted
  tier models as missing when only Ollama is unreachable.
- Playground content now clears the sticky topbar on anchor/restored scroll.

### Verification
- `cd backend && python -m pytest -q` -> 238 passed
- `cd frontend && npm.cmd run typecheck` -> passed
- `cd frontend && npm.cmd run test:run` -> 9 passed
- `cd frontend && npm.cmd run build` -> passed
- Live `Easy · Definition` `/infer`: HTTP 200 in ~1.0 s, `degraded=false`,
  `stop_reason=confidence_met`, response via `gemini/gemini-3.5-flash-lite`.

- Verification (2026-12-07T07:24:12Z): backend 255 passed (0 skipped), frontend 10 passed.

- Verification (2026-12-07T07:46:58Z): backend 257 passed (0 skipped), frontend 10 passed.

- Verification (2026-12-07T13:29:09Z): backend 263 passed (0 skipped), frontend 10 passed.

- Verification (2026-12-07T13:37:36Z): backend 263 passed (0 skipped), frontend 10 passed.
