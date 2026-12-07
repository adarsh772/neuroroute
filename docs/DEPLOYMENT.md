# Deployment Guide - Neon + Railway + Vercel

This is the production path used by the public demo:

```text
Browser
  -> Vercel (React/Vite static dashboard)
        -> VITE_API_URL
              -> Railway (FastAPI + LangGraph + LiteLLM)
                    -> DATABASE_URL
                          -> Neon Postgres (asyncpg, TLS required)
```

The backend is deployed as a Docker service from `backend/Dockerfile`. Railway
builds the image from the repository directory, injects `PORT`, and routes the
public domain to that port. `GET /health` is the health check.

## Current public deployment

| Surface | URL |
| --- | --- |
| Dashboard | https://neuroroute-rose.vercel.app |
| API | https://api-production-109cffc5.up.railway.app |
| Health | https://api-production-109cffc5.up.railway.app/health |
| Source | https://github.com/adarsh772/neuroroute |

Railway project `neuroroute`, service `api`; Neon project `neuroroute`
(`aws-us-east-2`); Vercel project `neuroroute`.

## 1. Prerequisites

```powershell
# One-time tooling
winget install --id GitHub.cli -e
npm.cmd install -g neonctl @railway/cli vercel

# Authenticate each CLI (interactive)
gh auth login
neonctl auth
railway login
vercel login
```

The same result can be produced from the Neon, Railway, and Vercel dashboards
if you prefer not to use local CLIs.

## 2. Neon Postgres

Create the project and copy the pooled connection string:

```powershell
neonctl projects create `
  --name neuroroute `
  --org-id <org-id> `
  --region-id aws-us-east-2 `
  --database neuroroute `
  --role neuroroute_owner `
  --pg-version 17

neonctl connection-string --project-id <project-id> --database-name neuroroute
```

The URL usually looks like:

```text
postgresql://USER:PASSWORD@ep-xxxx.us-east-2.aws.neon.tech/neuroroute?sslmode=require
```

NeuroRoute converts `postgres://` / `postgresql://` to
`postgresql+asyncpg://`, strips `channel_binding`, and enables TLS for
`*.neon.tech` hosts automatically. No manual URL rewriting is needed.

On first boot, `seed_demo_traces()` inserts 42 labelled demo telemetry rows if
the table is empty, so the dashboard is populated for visitors. Set
`SEED_DEMO_DATA=false` to disable this.

## 3. Railway backend

`backend/railway.json` selects the Dockerfile builder and the `/health` health
check. The slim `backend/requirements-prod.txt` skips optional torch/qdrant
downloads and uses the numpy + hashing fallbacks.

### Create the project and service

Run from the repository root:

```powershell
cd backend

# Creates and links the Railway project to this directory.
railway init --name neuroroute --json

# Creates the API service inside the linked project.
railway add --service api --json

# Deploy the Dockerfile in this directory.
railway up --yes --service api
```

If `railway init` asks for a workspace, choose the workspace that owns the
project. The CLI stores the link locally; do not commit it.

### Environment variables

Set these in the Railway service dashboard, or with the CLI. Using `--stdin`
keeps secret values out of your shell history:

```powershell
railway variable set DATABASE_URL --stdin --skip-deploys --service api
# paste the Neon URL, press Enter, then Ctrl+Z + Enter on Windows

railway variable set GROQ_API_KEY --stdin --skip-deploys --service api
railway variable set GEMINI_API_KEY --stdin --skip-deploys --service api
railway variable set OPENROUTER_API_KEY --stdin --skip-deploys --service api
railway variable set TAVILY_API_KEY --stdin --skip-deploys --service api
```

| Variable | Required | Notes |
| --- | --- | --- |
| `DATABASE_URL` | yes | Neon URL with `sslmode=require` |
| `FRONTEND_URL` | yes | Final Vercel origin; CORS is read from this |
| `GROQ_API_KEY` | one of three | small/medium + audio |
| `GEMINI_API_KEY` | one of three | large + vision |
| `OPENROUTER_API_KEY` | one of three | medium/large/verifier |
| `TAVILY_API_KEY` | no | live web search |
| `SEED_DEMO_DATA` | no | default `true`; seed 42 traces on an empty DB |
| `SEED_DEMO_TRACE_COUNT` | no | default `42` (allowed range 30-50) |
| `INFERENCE_RATE_LIMIT` | no | default `12/minute` |
| `OLLAMA_API_BASE` | no | leave empty in production |

Never paste secrets into the repository or README. The app logs only key
presence (`groq=yes gemini=yes openrouter=yes`), never values.

After adding or changing variables, redeploy:

```powershell
railway redeploy --yes --service api
```

### Public API domain

```powershell
railway domain --service api --json
```

Copy the generated `https://...up.railway.app` URL. Set `FRONTEND_URL` after
the Vercel deployment from step 4, then redeploy once more.

## 4. Vercel frontend

```powershell
cd frontend
vercel link
vercel env add VITE_API_URL production
# paste: https://<railway-service>.up.railway.app
vercel --prod --yes
```

`frontend/vercel.json` builds with Vite, serves `dist`, and rewrites SPA routes
to `index.html`. The client appends `/api/v1` when `VITE_API_URL` is just an
origin, so the Railway origin is enough.

Copy the production Vercel URL, then update Railway:

```powershell
railway variable set FRONTEND_URL --stdin --skip-deploys --service api
# paste the exact https://<project>.vercel.app origin
railway redeploy --yes --service api
```

Finally, put the Vercel URL and the Railway `/health` URL in the top of
`README.md` and push the final commit.

## 5. Smoke test

```powershell
curl.exe https://<railway-service>.up.railway.app/health

curl.exe -X POST https://<railway-service>.up.railway.app/api/v1/infer `
  -H "Content-Type: application/json" `
  -d "{\"prompt\":\"What is the capital of France?\"}"

curl.exe https://<project>.vercel.app/
```

Expected:

- `/health` returns `200` with `database.status="ok"` and provider key
  presence (never key values).
- `/infer` returns a non-empty `answer`, `tokens > 0`, and a `trace_id`.
- The dashboard loads with seeded metrics and editable playground prompts.
- The 13th inference request in a minute from one IP returns `429` with a
  structured `rate_limit_exceeded` error and `Retry-After`.

## 6. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `InvalidCatalogName` / DB connection refused | Re-copy the Neon connection string; confirm the database exists |
| `ssl` error on Neon | Keep `sslmode=require`; NeuroRoute maps it to asyncpg TLS |
| CORS error from Vercel | Set `FRONTEND_URL` to the exact Vercel URL and redeploy |
| `429` from Railway | Usage limits are small; keep the 12/min inference limit |
| Build fails on torch/qdrant | Confirm Railway is using `backend/Dockerfile` and `requirements-prod.txt` |
| Cold start > 30 s | The slim image avoids torch; LiteLLM import is warmed on startup |
| Dashboard empty | Confirm `SEED_DEMO_DATA=true` and the DB was empty on first boot |
