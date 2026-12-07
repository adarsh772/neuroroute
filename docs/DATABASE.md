# Database Schema — NeuroRoute

## 1. Engine & Strategy

- **Dev:** SQLite (`aiosqlite`) for zero-friction local startup.
- **Prod:** PostgreSQL 15+ via `DATABASE_URL`, `asyncpg`, and SQLAlchemy 2.0.
  `postgres://` and `postgresql://` URLs are normalised to
  `postgresql+asyncpg://`; `sslmode=require`/`channel_binding` are mapped to
  asyncpg TLS, including Neon hosts.
- **Initialization:** `init_db()` runs `Base.metadata.create_all` and then an
  idempotent additive migration for Phase 4 trace columns. Existing Phase 1-3
  SQLite databases are upgraded in place without dropping traces.
- **Demo seed:** when the table is empty and `SEED_DEMO_DATA=true` (default),
  startup inserts 30-50 realistic synthetic traces (`SEED_DEMO_TRACE_COUNT=42`)
  labelled `plan_source="seed"` / `router_source="seed"`. Real traffic is never
  mixed with the seed because the seed is skipped as soon as a trace exists.
- **Writes:** every completed graph run is persisted, including degraded and
  unsupported-modality runs. A graph failure before a valid final state returns
  `502` and is not persisted.

## 2. Tables

### `inference_traces`

Stores every execution trace, routing decision, and performance metric.

- `id` (UUID, PK)
- `created_at` (DateTime, indexed)
- `request_id` (String(64), nullable, indexed — same UUID as `id`)
- `prompt` (Text, not null)
- `complexity_tier` (String: `easy` | `moderate` | `high_risk`, indexed)
- `complexity_score` (Float: `0.0` to `1.0`)
- `planned_pathway` (JSON: ordered list of planned nodes)
- `executed_pathway` (JSON: actual nodes executed including escalations)
- `used_rag` (Boolean, default False)
- `used_tools` (Boolean, default False)
- `used_verifier` (Boolean, default False)
- `escalated` (Boolean, default False, indexed)
- `escalation_count` (Integer, default 0)
- `escalation_reason` (String(255), nullable)
- `escalation_history` (JSON: list of escalation records)
- `confidence_score` (Float: `0.0` to `1.0`)
- `confidence_passed` (Boolean, default False, indexed)
- `confidence_breakdown` (JSON: score components and reasons)
- `verification` (JSON, nullable: verifier verdict, score, issues, critique)
- `degraded` (Boolean, default False, indexed)
- `degradation_reasons` (JSON: list of reason strings)
- `response_tier` (String(20), nullable: final `small` | `medium` | `large`)
- `total_latency_ms` (Float, not null)
- `total_tokens` (Integer, not null)
- `estimated_cost_usd` (Float, not null)
- `baseline_cost_usd` (Float, not null — projected or measured fixed Large cost)
- `baseline_latency_ms` (Float, not null — projected or measured fixed latency)
- `baseline_source` (String(20), default `projected` — `projected` | `measured`)
- `node_timings` (JSON: structured `NodeTiming` records for every node)
- `final_response` (Text, not null)

### `benchmark_runs`

Stores batch evaluation runs comparing a Fixed Large Pipeline vs. NeuroRoute.

- `id` (UUID, PK)
- `run_name` (String)
- `created_at` (DateTime)
- `dataset_size` (Integer)
- `fixed_avg_latency_ms` (Float)
- `adaptive_avg_latency_ms` (Float)
- `fixed_total_cost_usd` (Float)
- `adaptive_total_cost_usd` (Float)
- `accuracy_retention_pct` (Float — confidence-pass/non-degraded proxy)
- `summary_json` (JSON: baseline mode, prompt IDs, passed count, generated_at)

## 3. Additive Migration

The Phase 4 columns added to an existing `inference_traces` table are:

```text
request_id
escalation_count
escalation_history
confidence_passed
confidence_breakdown
verification
degraded
degradation_reasons
response_tier
baseline_source
node_timings
```

Indexes are created for `request_id`, `confidence_passed`, and `degraded` when
missing. The migration is intentionally additive; no existing columns are
renamed or removed.

## 4. Baseline Semantics

- **projected** (default): large-tier input/output pricing applied to the raw
  prompt plus the adaptive answer's completion tokens; latency uses the
  configured large-tier `typical_latency_ms`.
- **measured** (opt-in only): one fixed-large model call per prompt, cached for
  `BASELINE_MEASURED_CACHE_TTL_S`, never triggered by `/infer` or `/metrics`.
