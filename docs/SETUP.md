# Environment & Setup Guide — NeuroRoute

## 1. Prerequisites

- Python 3.10+
- Node.js 20+ and `npm`
- At least one hosted provider key: Groq, Google Gemini, or OpenRouter
- Optional: Tavily key for live web search
- Optional: Ollama for a fully offline mode (not required)

## 2. Install backend dependencies

```powershell
cd backend
python -m pip install -r requirements.txt
```

If you use `uv`:

```powershell
cd backend
uv pip install -r requirements.txt
```

## 3. Configure secrets

```powershell
Copy-Item backend\.env.example backend\.env
```

Paste the keys you actually have into `backend/.env`:

| Variable | Used for | Required |
| --- | --- | --- |
| `GROQ_API_KEY` | Groq small/audio fallback | One provider minimum |
| `GEMINI_API_KEY` | Gemini 3.5 Flash Lite / Flash vision | One provider minimum |
| `OPENROUTER_API_KEY` | Medium, large, and verifier tiers | One provider minimum |
| `DATABASE_URL` | SQLite locally, Neon/Postgres in production | Optional |
| `FRONTEND_URL` | Exact Vercel origin for CORS | Production only |
| `TAVILY_API_KEY` | Live web search | Optional |
| `SEED_DEMO_DATA` | 42 demo traces on an empty DB | Optional (default true) |
| `INFERENCE_RATE_LIMIT` | slowapi limit on inference routes | Optional (default 12/minute) |

`backend/.env` is gitignored. Never commit it, paste it into a ticket, or print it. The startup banner reports presence only, for example:

```text
provider keys present: groq=yes gemini=yes openrouter=yes tavily=no
```

## 4. Verify configured models

```powershell
python scripts/check_models.py --live
```

This prints each tier, its fallbacks, provider, model family, and a tiny live ping. It never prints a key. The verifier must come from a different model family than the answering tiers; the script warns if it does not.

## 5. Start the backend

```powershell
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

Health: `http://localhost:8000/api/v1/health`

### PostgreSQL / Neon

The local default is SQLite. To use Postgres, set `DATABASE_URL` to the Neon
connection string (the same value works with `sslmode=require`):

```powershell
$env:DATABASE_URL = "postgresql://user:password@ep-xxxx.us-east-2.aws.neon.tech/neuroroute?sslmode=require"
python -m uvicorn app.main:app --reload --port 8000
```

On an empty database the startup hook inserts 42 labelled demo traces. Set
`SEED_DEMO_DATA=false` to skip this.

## 6. Start the frontend

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173`. Copy `frontend/.env.example` to
`frontend/.env.local` and set `VITE_API_URL` (the older
`VITE_API_BASE_URL` still works). The client appends `/api/v1` when you pass
only an origin.

## 7. Generate measured evidence

```powershell
python scripts/run_full_eval.py --quick --mode measured
python scripts/sync_readme_results.py
```

- `--quick` runs 5 easy + 5 moderate + 5 high-risk prompts.
- `--full` runs all 53 prompts.
- `--resume` continues from the partial JSON after a quota block.
- `--min-interval 1.0` adds global pacing between prompts.
- Per-provider token buckets and `429` backoff (honouring `Retry-After`) live in `backend/app/nodes/models.py`.

A blocked run leaves `backend/eval_results/results-*-partial.json` with the completed prompt count and prints `Partial progress: N of M`. It never fills in missing numbers.

## 8. Optional offline mode (Ollama)

Hosted providers are always primary and are what the measured results use. To
add local models as a last-resort fallback, set both `OLLAMA_API_BASE` and
`OLLAMA_FALLBACK_MODELS` (for example `llama3.1:8b,qwen2.5:7b`). Leaving either
empty keeps Ollama completely out of the routing chain. Ollama is not required
for setup, tests, or the demo.

## 9. Submission hygiene

```powershell
python scripts/prepare_submission.py --check
python scripts/prepare_submission.py
```

`--check` scans the packaged tree for provider key prefixes and stray `.env`, database, `dist`, and `backend/data` artefacts. The default command stages a clean copy and writes `../neuroroute_submission.zip`.

## 10. Troubleshooting

See [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) for provider prefix, retired-model, quota, and Windows `npm.cmd` notes.

<!-- TESTS:START -->
Backend: **263 passed**, 0 skipped · Frontend: **10 passed** (passed) · synced 2026-12-07T13:37:36Z
<!-- TESTS:END -->
