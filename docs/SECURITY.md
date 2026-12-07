# Security & Safeguards — NeuroRoute

- **Sandboxed Tool Execution:** Never pass raw LLM output to `eval()` or
  `exec()`. Use AST-based safe math parsing for calculator tools.
- **Budget & Loop Protection:** Enforce a hard cap (`max_escalations = 2`) in
  LangGraph state so low-confidence loops cannot cause infinite token burn.
- **Prompt Injection Defense:** Wrap retrieved RAG chunks in explicit XML
  delimiters (`<retrieved_context>...</retrieved_context>`) and instruct models
  to treat retrieved text strictly as untrusted data.
- **Request Size Limits:** Reject bodies above `MAX_REQUEST_BYTES` (default
  `12000000` bytes) with a structured `413` response. Prompts are capped at
  `MAX_PROMPT_CHARS` (default `32000`).
- **Rate Limiting:** Apply a fixed-window limit of `RATE_LIMIT_REQUESTS` per
  `RATE_LIMIT_WINDOW_S` per client IP (defaults `60` per `60s`) and a
  `slowapi` limit of `INFERENCE_RATE_LIMIT` (default `12/minute`) on `/infer`,
  `/route`, and `/compare`. Both return a structured `429` with `Retry-After`.
  Health checks are exempt. The limiter is process-local; use Redis or a
  gateway limiter for multi-worker deployments.
- **Pagination Bounds:** Trace pages default to `20` and are capped at `100`.
- **Error Disclosure:** All handled errors return a stable
  `{"error": {"code", "message", "details", "request_id"}}` envelope. Validation
  errors omit raw input values.
- **Baseline Cost Control:** Projected baselines are the default and never call
  a model. Measured baselines are opt-in, sequential, cached, and never
  triggered by `/infer` or `/metrics`.
- **Secrets Management:** Store API keys (Groq/Gemini/OpenRouter) only in
  `.env` or the platform secret store; never commit `.env` to Git.

## Secrets handling

- **Rotation:** Treat every key in `backend/.env` as a local development
  credential. Rotate a key immediately if it was ever printed, pasted into a
  ticket, or committed. Free-tier keys are easy to replace; never reuse a
  rotated key in a different environment.
- **Packaging:** `scripts/prepare_submission.py` stages a clean copy that
  excludes `backend/.env`, databases, build output, `node_modules`, caches, and
  `backend/data`. It scans every text file that would ship for common provider
  prefixes (`gsk_`, `AIza`, `AQ.`, `sk-or-`, `tvly-`, `sk-`) and aborts if a
  real-looking key is found. `--check` performs the same scan without writing a
  zip.
- **Never read `.env` into logs or chat:** health checks and the startup banner
  report only `groq=yes gemini=no openrouter=yes tavily=no`, never values.
- **Local hygiene:** `backend/.env` is gitignored, as are `*.db`, `frontend/dist`,
  `node_modules`, and `backend/data`. Run the packager with `--check` before
  handing the repository to anyone.
