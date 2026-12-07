# API Specification — NeuroRoute

## 1. Base Conventions

- **Base URL:** `http://localhost:8000/api/v1`
- **Content-Type:** `application/json`
- **Authentication:** none in the MVP; deploy behind an authenticated gateway in production.
- **Request ID:** every response includes `X-Request-ID`. A valid UUID sent in that header is echoed; otherwise the server generates one.
- **Body limit:** `256 KiB` (`262144` bytes) by default.
- **Prompt limit:** `32,000` characters by default.
- **Rate limit:** `60` requests per `60` seconds per client IP by default. Health endpoints are exempt.
- **Trace identity:** the persisted `request_id` is the same UUID as the inference trace `id` / `trace_id`.

All limits and baseline/benchmark settings are environment-configurable; see
`backend/.env.example`.

## 2. Error Envelope

Every handled error uses the same structured shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed",
    "details": [
      {
        "loc": ["body", "prompt"],
        "msg": "String should have at least 1 character",
        "type": "string_too_short"
      }
    ],
    "request_id": "4f47b8e8-2a96-4b44-bc9b-7d9e2b9a9f42"
  }
}
```

Common status codes:

| Status | Code | Meaning |
| --- | --- | --- |
| `400` | `invalid_time_window` | `start` is later than `end`. |
| `404` | `trace_not_found` | The requested trace UUID does not exist. |
| `413` | `payload_too_large` | Request body exceeds `MAX_REQUEST_BYTES`. |
| `422` | `validation_error` | Request body/query validation failed. |
| `429` | `rate_limit_exceeded` | Client exceeded the global `RATE_LIMIT_REQUESTS` guard or the `12/minute` `slowapi` limit on `/infer`, `/route`, and `/compare`. Includes `Retry-After`. |
| `502` | `model_unavailable` | Graph/model execution failed before a valid trace existed. |
| `503` | `database_error` | Persistence failed. |
| `500` | `internal_error` | Unexpected server error. |

## 3. Health

### `GET /health`

### `GET /api/v1/health`

Both routes return `200` with an overall status of `ok` or `degraded`.
A degraded dependency does **not** change the HTTP status code.

```json
{
  "status": "ok",
  "database": {
    "status": "ok",
    "reachable": true
  },
  "ollama": {
    "status": "ok",
    "reachable": true,
    "latency_ms": 4.21,
    "models": ["qwen2.5:1.5b", "qwen2.5:7b", "qwen2.5:14b"],
    "error": null
  },
  "provider": {
    "status": "ok",
    "required_models": ["qwen2.5:1.5b", "qwen2.5:7b", "qwen2.5:14b"],
    "missing_models": []
  },
  "version": "0.1.0",
  "uptime_s": 123.45
}
```

## 4. Inference

### `POST /infer`

Executes adaptive inference with dynamic routing, confidence checking, and
auto-escalation within the request budget. This is the canonical endpoint.

### `POST /route`

Alias for `POST /infer`; the request and response contracts are identical.
`POST /chat` is intentionally deferred and is not part of the Phase 4 contract.

**Request body:**

```json
{
  "prompt": "Explain quantum entanglement and verify mathematical Bell inequality bounds.",
  "budget": {
    "max_latency_ms": 3000,
    "max_cost_usd": 0.05,
    "min_confidence": 0.8
  },
  "force_pathway": null
}
```

- `prompt` — required, `1..32000` characters.
- `budget` — optional per-request limits. If omitted, the latency cap is scaled
  by complexity/pathway (about 5 s easy, 12 s moderate, 25 s high-risk/large).
  An explicit budget is preserved exactly.
- `force_pathway` — optional debug/demo override. Allowed nodes:
  `estimator`, `retriever`, `tool`, `small_llm`, `medium_llm`, `large_llm`,
  `verifier`, `confidence`.

**Response `200`:**

```json
{
  "trace_id": "4f47b8e8-2a96-4b44-bc9b-7d9e2b9a9f42",
  "request_id": "4f47b8e8-2a96-4b44-bc9b-7d9e2b9a9f42",
  "created_at": "2026-12-05T21:30:00Z",
  "final_response": "Quantum entanglement is ...",
  "complexity_tier": "high_risk",
  "complexity_score": 0.84,
  "planned_pathway": [
    "estimator",
    "retriever",
    "large_llm",
    "verifier",
    "confidence",
    "finalize"
  ],
  "executed_pathway": [
    "estimator",
    "retriever",
    "large_llm",
    "verifier",
    "confidence",
    "finalize"
  ],
  "used_rag": true,
  "used_tools": false,
  "used_verifier": true,
  "escalated": false,
  "escalation_count": 0,
  "escalation_reason": null,
  "escalation_history": [],
  "confidence_score": 0.86,
  "confidence_passed": true,
  "confidence_breakdown": {
    "score": 0.86,
    "reasons": []
  },
  "verification": {
    "verdict": "pass",
    "score": 0.9,
    "issues": []
  },
  "degraded": false,
  "degradation_reasons": [],
  "response_tier": "large",
  "total_latency_ms": 1840.2,
  "total_tokens": 512,
  "estimated_cost_usd": 0.0041,
  "baseline_cost_usd": 0.0062,
  "baseline_latency_ms": 2200.0,
  "baseline_source": "projected",
  "cost_savings_usd": 0.0021,
  "cost_savings_pct": 33.87,
  "latency_savings_ms": 359.8,
  "latency_savings_pct": 16.35,
  "node_timings": [
    {
      "node": "estimator",
      "status": "ok",
      "started_at": "2026-12-05T21:30:00Z",
      "duration_ms": 2.1,
      "model": null,
      "tier": null,
      "prompt_tokens": 0,
      "completion_tokens": 0,
      "total_tokens": 0,
      "cost_usd": 0.0,
      "error": null,
      "metadata": {}
    }
  ]
}
```

The full trace is persisted for every completed graph run, including degraded
and unsupported-modality runs. If execution fails before a valid graph state is
produced, the API returns `502` and does not persist a trace.

`/infer` and `/route` always use the projected baseline and never make an extra
large-model call.

## 5. Fixed vs. Adaptive Comparison

### `POST /compare`

Runs adaptive inference and returns the adaptive response alongside a
fixed-large baseline comparison.

**Request body:**

```json
{
  "prompt": "Explain quantum entanglement and verify mathematical Bell inequality bounds.",
  "budget": {
    "max_latency_ms": 3000,
    "max_cost_usd": 0.05,
    "min_confidence": 0.8
  },
  "force_pathway": null,
  "baseline_mode": "projected"
}
```

`baseline_mode` is `projected` (default) or `measured`.

- **projected** — applies configured large-tier pricing to the raw prompt tokens
  plus the adaptive answer's completion tokens, and uses the configured
  large-tier `typical_latency_ms`. No extra model call.
- **measured** — explicitly opts into one fixed-large model call. Calls are
  sequential, cached by prompt for `BASELINE_MEASURED_CACHE_TTL_S`, and capped
  by `BASELINE_MAX_MEASURED_CALLS_PER_REQUEST`.

**Response `200`:**

```json
{
  "adaptive": {
    "trace_id": "4f47b8e8-2a96-4b44-bc9b-7d9e2b9a9f42",
    "request_id": "4f47b8e8-2a96-4b44-bc9b-7d9e2b9a9f42",
    "final_response": "Quantum entanglement is ...",
    "baseline_source": "projected",
    "estimated_cost_usd": 0.0041,
    "baseline_cost_usd": 0.0062
  },
  "fixed": {
    "mode": "projected",
    "model": "ollama/qwen2.5:14b",
    "latency_ms": 2200.0,
    "cost_usd": 0.0062,
    "prompt_tokens": 24,
    "completion_tokens": 128,
    "final_response": null,
    "cached": false
  },
  "savings": {
    "cost_savings_usd": 0.0021,
    "cost_savings_pct": 33.87,
    "latency_savings_ms": 359.8,
    "latency_savings_pct": 16.35
  }
}
```

The `adaptive` object contains the full inference response fields documented in
Section 4; the example is abbreviated.

## 6. Metrics

### `GET /metrics`

Returns aggregate KPIs for persisted traces.

**Query parameters:**

| Name | Type | Description |
| --- | --- | --- |
| `start` | ISO-8601 datetime | Optional inclusive lower bound on `created_at`. |
| `end` | ISO-8601 datetime | Optional inclusive upper bound on `created_at`. |

**Response `200`:**

```json
{
  "total_requests": 42,
  "total_adaptive_cost_usd": 0.0412,
  "total_baseline_cost_usd": 0.0874,
  "cost_savings_usd": 0.0462,
  "cost_savings_pct": 52.86,
  "avg_adaptive_latency_ms": 640.2,
  "avg_baseline_latency_ms": 2200.0,
  "latency_savings_ms": 1559.8,
  "latency_savings_pct": 70.9,
  "avg_confidence": 0.83,
  "escalation_rate": 0.142857,
  "degraded_rate": 0.047619,
  "total_tokens": 21440,
  "tier_counts": {
    "easy": 20,
    "moderate": 14,
    "high_risk": 8
  },
  "window_start": null,
  "window_end": null,
  "generated_at": "2026-12-05T21:30:00Z"
}
```

`/metrics` never calls a baseline model.

## 7. Trace History

### `GET /traces`

Returns persisted traces newest-first.

**Query parameters:**

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `limit` | integer | `20` | Page size, `1..100`. |
| `offset` | integer | `0` | Pagination offset. |
| `complexity_tier` | string | none | `easy`, `moderate`, or `high_risk`. |
| `escalated` | boolean | none | Filter by escalation flag. |
| `start` | ISO-8601 datetime | none | Inclusive lower bound on `created_at`. |
| `end` | ISO-8601 datetime | none | Inclusive upper bound on `created_at`. |

**Response `200`:**

```json
{
  "items": [
    {
      "trace_id": "4f47b8e8-2a96-4b44-bc9b-7d9e2b9a9f42",
      "created_at": "2026-12-05T21:30:00Z",
      "prompt": "Explain quantum entanglement ...",
      "complexity_tier": "high_risk",
      "complexity_score": 0.84,
      "planned_pathway": ["estimator", "retriever", "large_llm"],
      "executed_pathway": ["estimator", "retriever", "large_llm"],
      "used_rag": true,
      "used_tools": false,
      "used_verifier": true,
      "escalated": false,
      "escalation_count": 0,
      "escalation_reason": null,
      "confidence_score": 0.86,
      "confidence_passed": true,
      "degraded": false,
      "degradation_reasons": [],
      "response_tier": "large",
      "total_latency_ms": 1840.2,
      "total_tokens": 512,
      "estimated_cost_usd": 0.0041,
      "baseline_cost_usd": 0.0062,
      "baseline_latency_ms": 2200.0
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

### `GET /traces/{trace_id}`

Returns the complete trace, including `node_timings`, `escalation_history`,
`confidence_breakdown`, and `verification`. The response is the full trace
record plus a `trace_id` alias for `id`.

Returns `404` with code `trace_not_found` when the UUID is unknown or invalid.

## 8. Benchmark

### `POST /benchmark/run`

Runs the 53-prompt benchmark suite sequentially: 15 easy, 15 moderate, 15
high-risk, and 8 adversarial prompts. The benchmark persists one
`benchmark_runs` summary row and, by default, every per-prompt inference trace.

**Request body:**

```json
{
  "run_name": "phase4-baseline",
  "baseline_mode": "projected",
  "prompt_ids": null,
  "persist_traces": true
}
```

- `run_name` — required, `1..128` characters.
- `baseline_mode` — optional `projected` or `measured`; defaults to configured
  benchmark mode.
- `prompt_ids` — optional subset of dataset IDs, at most 53.
- `persist_traces` — whether per-prompt traces are stored.

**Response `200`:**

```json
{
  "run_id": "b5a1b4d0-0e2c-4f2f-8f5b-5d6f8a0c9e11",
  "run_name": "phase4-baseline",
  "created_at": "2026-12-05T21:30:00Z",
  "dataset_size": 53,
  "baseline_mode": "projected",
  "fixed_avg_latency_ms": 2200.0,
  "adaptive_avg_latency_ms": 640.2,
  "fixed_total_cost_usd": 0.093,
  "adaptive_total_cost_usd": 0.041,
  "cost_savings_usd": 0.052,
  "cost_savings_pct": 55.91,
  "latency_savings_ms": 1559.8,
  "latency_savings_pct": 70.9,
  "accuracy_retention_pct": 93.3333,
  "results": [
    {
      "prompt_id": "easy-capital",
      "category": "easy",
      "prompt": "What is the capital of France?",
      "adaptive_cost_usd": 0.0002,
      "baseline_cost_usd": 0.0004,
      "adaptive_latency_ms": 420.0,
      "baseline_latency_ms": 2200.0,
      "confidence_score": 0.91,
      "confidence_passed": true,
      "degraded": false,
      "escalated": false,
      "trace_id": "4f47b8e8-2a96-4b44-bc9b-7d9e2b9a9f42"
    }
  ],
  "summary": {
    "baseline_mode": "projected",
    "accuracy_retention_proxy": "confidence_passed_and_not_degraded",
    "prompt_ids": ["easy-capital"],
    "passed_count": 1,
    "dataset_size": 1,
    "generated_at": "2026-12-05T21:30:00Z"
  }
}
```

`accuracy_retention_pct` is a documented proxy: the percentage of benchmark
prompts whose adaptive run passed the confidence gate and was not degraded. The
MVP dataset has no ground-truth answer labels, so it is not a semantic accuracy
score.

## 9. Optimizer endpoints

### `POST /api/v1/optimizer/retrain`

Learns a new contextual-bandit policy from persisted traces.

```json
{ "min_samples": 3, "activate": true }
```

### `GET /api/v1/optimizer/policy`

Returns the active policy. `policy.contexts` contains one entry per
`(complexity_tier, needs_rag, needs_tool, modality)` bucket. Each arm reports
`alpha`, `beta`, `mean`, `n`, `avg_cost_usd`, and `avg_latency_ms`; each bucket
reports `target_tier`, `static_tier`, `samples`, `pass_rate`, and
`bandit_choice`.

### `POST /api/v1/optimizer/rollback`

```json
{ "version": 2 }
```

Activates a previous `policy_state` version. Returns the same `PolicyResponse`
shape as `GET /optimizer/policy`; unknown versions return `404`.

### `GET /api/v1/optimizer/curve`

Returns the latest `backend/eval_results/optimizer_curve_*.json`:

```json
{
  "available": true,
  "path": "backend/eval_results/optimizer_curve_20261207T080000Z.json",
  "command": "python scripts/run_optimizer_curve.py --rounds 4",
  "rounds": [
    {
      "round": 1,
      "requests": 30,
      "avg_cost_usd": 0.0004,
      "accuracy_pct": 86.1,
      "cheapest_sufficient_rate": 0.73,
      "escalation_rate": 0.1
    }
  ],
  "before": {},
  "after": {},
  "generated_at": "2026-12-07T08:00:00Z"
}
```

When no curve exists, `available` is `false` and the UI shows the exact command
to generate one.

## 10. Latest measured benchmark

### `GET /api/v1/benchmark/latest-results`

Reads the newest `backend/eval_results/results-*.json` for the Metrics Pareto
chart. Returns `{"available": false, "benchmark": null}` when no run exists.
The benchmark payload includes `ablations`, so the UI can plot adaptive,
fixed-large, fixed-small, and no-augmentation arms on cost vs accuracy.

## 11. OpenAPI

Interactive OpenAPI documentation is available at `/docs` and the raw schema at
`/openapi.json`.
