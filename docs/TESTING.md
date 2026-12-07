# Testing & QA Strategy — NeuroRoute

## 1. Test Categories

- **Unit Tests (`backend/tests/test_estimator.py`):** Verify easy prompts route
  to `small_llm`, document queries trigger `rag`, and high-risk queries trigger
  `large_llm + verifier`.
- **Escalation Tests (`backend/tests/test_escalation.py`):** Mock a low
  confidence score (`0.45`) on `small_llm` and assert automatic escalation to
  `medium_llm` / `large_llm` while respecting `max_cost_usd`.
- **Repository Tests (`backend/tests/test_repository.py`):** Exercise trace
  round-trips, additive Phase 4 fields, list filters, aggregate metrics,
  baseline updates, and benchmark summary persistence against isolated async
  SQLite databases.
- **Baseline Tests (`backend/tests/test_baseline.py`):** Verify projected
  large-tier pricing/latency, savings math, and measured-baseline TTL caching.
- **API Integration Tests (`backend/tests/test_api.py`):** Use
  `httpx.AsyncClient` with `ASGITransport` to test `/infer`, `/route`,
  `/compare`, `/metrics`, `/traces`, `/traces/{id}`, `/benchmark/run`, and
  health routes. Covers validation, oversized bodies, rate limiting, request
  IDs, persistence, projected/measured baselines, and `502` no-persist behavior.
- **Benchmark Tests (`backend/tests/test_benchmark.py`):** Verify the 53-prompt
  dataset shape (15/15/15/8), sequential runner aggregation, trace persistence,
  and summary persistence.
- **Graph Tests (`backend/tests/test_graph.py`):** Cover the compiled Phase 3
  workflow, escalation gates, forced pathways, unsupported modalities, and
  telemetry aggregation with fake models/retrieval.
- **Production Tests (`backend/tests/test_seed.py`, `test_config_and_phase1.py`):**
  Cover the empty-database demo seed (count, labels, idempotency), Postgres URL
  normalisation/Neon TLS, `FRONTEND_URL` CORS resolution, opt-in Ollama
  fallbacks, and the slowapi inference limit.

## 2. Test Fixtures

- `db_session` provides a temporary `sqlite+aiosqlite` database with the full
  metadata schema.
- `api_client` overrides the FastAPI `get_session` dependency, disables both the
  ASGI limiter and the slowapi inference limiter by default, and restores global
  app state after each test.
- Fake `call_model`, retrieval, and graph functions keep tests deterministic and
  free of Ollama/Qdrant/network dependencies.
- The autouse hermetic fixture disables the demo seed so metrics assertions are
  not polluted by synthetic rows.

## 3. Commands

```bash
cd backend
python -m pytest -q
python -m pip check
```

The full suite currently reports **263 passed** and no broken requirements.

<!-- TESTS:START -->
Backend: **263 passed**, 0 skipped · Frontend: **10 passed** (passed) · synced 2026-12-07T13:37:36Z
<!-- TESTS:END -->
