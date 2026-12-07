# System Architecture — NeuroRoute

## 1. High-Level Data Flow

`Client Request -> FastAPI Gateway -> Complexity Estimator -> Dynamic Graph Builder (LangGraph) -> Execution Nodes (Small / RAG+Medium / Tools / Large+Verifier) -> Confidence Evaluator -> [Pass: Terminate | Fail & Budget Left: Escalate] -> Telemetry Logger -> Persistence -> Response + Trace`

The Phase 4 API adds fixed-large baseline comparison, aggregate metrics, trace
history, and a sequential 53-prompt benchmark suite on top of the Phase 3 graph.

## 2. Tech Stack

- **API Layer:** FastAPI (async Python 3.10+), Pydantic v2.
- **Orchestration Engine:** LangGraph (`StateGraph` with dynamic conditional routing and loop bounds).
- **Model Gateway:** LiteLLM with cloud-first tiers (Groq, Gemini, OpenRouter). Ollama is an optional last-resort fallback only when `OLLAMA_API_BASE` + `OLLAMA_FALLBACK_MODELS` are set.
- **Retrieval & Tools:** Qdrant (optional) with sentence-transformers or a deterministic hashing fallback + sandboxed Python/Search tool nodes.
- **Persistence:** SQLite (local/test) or PostgreSQL/Neon (prod) via SQLAlchemy async + `asyncpg`; in-process semantic prompt cache.
- **Frontend:** React 18, TypeScript, Tailwind CSS, Lucide Icons, Recharts / React Flow.

## 3. Repository Structure

```text
neuroroute/
├── AGENTS.md
├── README.md
├── CHANGELOG.md
├── docs/                  # Architecture & specification files
├── backend/
│   ├── app/
│   │   ├── main.py        # FastAPI app factory, lifespan, middleware, routes
│   │   ├── config.py      # Env settings, model tiers, pricing, API/baseline/benchmark
│   │   ├── schemas/       # Pydantic request, trace, and API models
│   │   ├── core/
│   │   │   ├── estimator.py   # Complexity, modality, RAG & risk scorer
│   │   │   ├── metrics.py     # Projected/measured baseline + savings
│   │   │   ├── graph.py       # Compatibility re-export for app/graph
│   │   │   ├── confidence.py  # Compatibility re-export for app/graph
│   │   │   └── budget.py      # Compatibility re-export for app/graph
│   │   ├── graph/
│   │   │   ├── workflow.py    # Compiled LangGraph pathway builder
│   │   │   ├── state.py       # Graph state aliases & initial state
│   │   │   ├── confidence.py  # Confidence estimator & escalation policy
│   │   │   ├── budget.py      # Token & latency budget tracker
│   │   │   ├── nodes.py       # Planner, escalation gate, finalizer
│   │   │   └── telemetry.py   # Node timing aggregation
│   │   ├── nodes/
│   │   │   ├── models.py      # Small, Medium, Large LLM callers via LiteLLM
│   │   │   ├── retriever.py   # Vector RAG node
│   │   │   ├── tools.py       # Calculator / code / external tool executor
│   │   │   └── verifier.py    # Cross-model verification & critique node
│   │   ├── services/
│   │   │   └── inference.py   # Graph execution + baseline + persistence
│   │   ├── benchmark/
│   │   │   ├── dataset.py     # 15 easy / 15 moderate / 15 high-risk / 8 adversarial
│   │   │   └── runner.py      # Sequential fixed-vs-adaptive benchmark
│   │   ├── api/
│   │   │   ├── infer.py       # POST /v1/infer, /v1/route, /v1/compare
│   │   │   ├── metrics.py     # GET /v1/metrics, /v1/traces, /v1/traces/{id}
│   │   │   ├── benchmark.py   # POST /v1/benchmark/run
│   │   │   ├── health.py      # GET /health and /v1/health
│   │   │   ├── errors.py      # Structured error envelope + handlers
│   │   │   ├── middleware.py  # Request ID, body limit, rate limit
│   │   │   ├── rate_limit.py  # In-process fixed-window limiter
│   │   │   ├── serializers.py # Internal record -> API response mapping
│   │   │   └── deps.py        # Shared FastAPI dependencies
│   │   └── db/
│   │       ├── models.py      # SQLAlchemy tables
│   │       ├── repository.py  # Async trace/metric/benchmark queries
│   │       └── session.py     # Engine, sessions, additive migration
│   └── tests/
└── frontend/
    ├── .env.example
    ├── vite.config.ts
    └── src/
        ├── api/           # Typed endpoint clients, errors, response contracts
        ├── components/    # UI primitives, pathway, inference, traces, benchmark
        ├── hooks/         # TanStack Query and workbench hooks
        ├── lib/           # Formatting, constants, URL, pathway aggregation
        ├── pages/         # Playground, Compare, Metrics, Health, Traces, Benchmark
        ├── styles/        # Tailwind v4 theme and dark-mode tokens
        └── test/          # Vitest setup
```

## 4. API Request Lifecycle

1. **CORS + Request ID middleware** attach a stable `X-Request-ID`.
2. **Body-size middleware** rejects bodies above `MAX_REQUEST_BYTES` with `413`.
3. **Rate limiting:** the ASGI limiter enforces `RATE_LIMIT_REQUESTS` per
   `RATE_LIMIT_WINDOW_S`; `slowapi` additionally enforces
   `INFERENCE_RATE_LIMIT` (default `12/minute`) on `/infer`, `/route`, and
   `/compare` per client IP. Health checks are exempt.
4. **Pydantic validation** enforces prompt length, field allow-lists, and query
   bounds.
5. **Service layer** generates a trace UUID, runs the compiled graph, maps the
   completed state to an `InferenceTraceRecord`, and persists it.
6. **Serializer layer** returns a flat response with adaptive cost, projected or
   measured baseline, and savings.
7. **Exception handlers** return the `{"error": {...}}` envelope for all handled
   failures.

## 5. Baseline Strategy

- `/infer` and `/route` always use the **projected** baseline. They never call
  the large model for comparison.
- `/compare` defaults to projected and allows `baseline_mode: "measured"`.
- Measured comparisons make one fixed-large call per prompt, are cached by
  prompt for a configurable TTL, and are never used by `/metrics`.
- Projected cost applies configured large-tier pricing to the raw prompt tokens
  plus the adaptive answer's completion tokens. Projected latency uses the
  configured large-tier `typical_latency_ms`.

## 6. Persistence & Trace Identity

- A single UUID is used for the graph `request_id` and the
  `inference_traces.id` / API `trace_id`.
- Every completed graph run is persisted, including degraded and
  unsupported-modality runs.
- If execution fails before producing a valid `prompt`/`final_response` state,
  the API returns `502` and no trace is written.
- `node_timings`, `escalation_history`, `confidence_breakdown`, and
  `verification` are stored as JSON columns for full trace inspection.

## 7. Benchmark Suite

The benchmark dataset contains 53 prompts: 15 easy, 15 moderate, 15 high-risk,
and 8 adversarial. `POST /api/v1/benchmark/run` executes adaptive,
fixed-large, and fixed-small arms sequentially and stores one `benchmark_runs`
summary row plus per-prompt traces unless `persist_traces=false`.

Accuracy is measured three ways in `app/benchmark/scoring.py`:

- deterministic keyword match against `expected_keywords`;
- a blind LLM judge from a different model family, using a reference answer or
  rubric;
- their combined score.

`scripts/run_full_eval.py` adds `--quick` (5 per category), `--full` (53),
`--resume` (partial JSON), and `--min-interval` (global pacing). It writes
`backend/eval_results/results-<timestamp>.json` and `docs/RESULTS.md`; the
README results block is synced by `scripts/sync_readme_results.py`. A blocked
run leaves a partial JSON labelled with the completed prompt count and never
invents the remainder.

## 8. Contextual-Bandit Optimizer

`app/core/optimizer.py` learns one policy per context
`(complexity_tier, needs_rag, needs_tool, modality)`. Each context has three
arms (`small`, `medium`, `large`) with Beta posteriors initialised from the
static policy. Reward is 1 when the confidence gate passed and, where available,
combined accuracy cleared the benchmark threshold; a configurable cost/latency
penalty is subtracted before selection.

Safety rails: `min_samples` before an arm can override static routing, a capped
exploration rate, a quality guard against lucky low-quality draws, and a hard
rule that high-risk buckets never explore and never drop below the static safe
tier. Posteriors and context statistics are persisted in `policy_state` with
versioning. `POST /api/v1/optimizer/rollback` activates a previous version;
`GET /api/v1/optimizer/curve` serves the latest optimizer-curve JSON.
