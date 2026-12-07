# Deployment Guide — Neon + Koyeb + Vercel

This is the free-tier production path used by the public demo:

```text
Browser
  └── Vercel (React/Vite static dashboard)
        └── VITE_API_URL
              └── Koyeb (FastAPI + LangGraph + LiteLLM)
                    └── DATABASE_URL
                          └── Neon Postgres (asyncpg, TLS required)
```

## 1. Prerequisites

```powershell
# One-time tooling
winget install --id GitHub.cli -e
npm.cmd install -g neonctl @koyeb/koyeb-cli vercel

# Authenticate each CLI (interactive)
gh auth login
neonctl auth
koyeb auth login
vercel login
```

The repository also works without local CLIs: create the Neon database, Koyeb
service, and Vercel project from their dashboards using the same values below.

## 2. Neon Postgres

```powershell
neonctl projects create --name neuroroute
neonctl connection-string --project-id <project-id> --database-name neuroroute
```

Copy the connection string. It usually looks like:

```text
postgresql://USER:PASSWORD@ep-xxxx.us-east-2.aws.neon.tech/neuroroute?sslmode=require
```

NeuroRoute converts `postgres://` / `postgresql://` to
`postgresql+asyncpg://`, strips `channel_binding`, and enables TLS for
`*.neon.tech` hosts automatically. No manual URL rewriting is needed.

Locally:

```powershell
cd backend
$env:DATABASE_URL = "postgresql://..."
python -m uvicorn app.main:app --reload --port 8000
```

On first boot, `seed_demo_traces()` inserts 42 labelled demo telemetry rows if
the table is empty, so the dashboard is populated for visitors. Set
`SEED_DEMO_DATA=false` to disable this.

## 3. Koyeb backend

The backend ships with `backend/Dockerfile` and `backend/requirements-prod.txt`
(the slim image skips optional torch/qdrant downloads and uses the numpy +
hashing fallbacks). `GET /health` is the health-check path.

### Option A — CLI from the repository

```powershell
koyeb app init neuroroute `
  --git github.com/<your-user>/neuroroute `
  --git-branch main `
  --git-dockerfile backend/Dockerfile `
  --ports 8000:http `
  --routes /:8000 `
  --env DATABASE_URL="postgresql://..." `
  --env FRONTEND_URL="https://neuroroute.vercel.app" `
  --env GROQ_API_KEY="..." `
  --env GEMINI_API_KEY="..." `
  --env OPENROUTER_API_KEY="..."
```

If your Koyeb CLI version uses an interactive builder, choose:

- Builder: **Dockerfile**
- Dockerfile path: `backend/Dockerfile`
- Port: `8000` (HTTP)
- Health check: `/health`
- Instance: free / nano

### Option B — Dashboard

1. **Create Service → GitHub → neuroroute**.
2. Builder: **Dockerfile**, path `backend/Dockerfile`.
3. Port `8000`, health check `/health`.
4. Add the environment variables below.
5. Deploy and copy the public URL, e.g.
   `https://neuroroute-api-<org>.koyeb.app`.

### Required Koyeb environment variables

| Variable | Required | Notes |
| --- | --- | --- |
| `DATABASE_URL` | yes | Neon URL with `sslmode=require` |
| `FRONTEND_URL` | yes | Vercel production URL; CORS is read from this |
| `GROQ_API_KEY` | one of three | small/medium + audio |
| `GEMINI_API_KEY` | one of three | large + vision |
| `OPENROUTER_API_KEY` | one of three | medium/large/verifier |
| `TAVILY_API_KEY` | no | live web search |
| `SEED_DEMO_DATA` | no | default `true` |
| `INFERENCE_RATE_LIMIT` | no | default `12/minute` |
| `OLLAMA_API_BASE` | no | leave empty in production |

Never paste secrets into the repository or README. The app logs only key
presence (`groq=yes gemini=yes openrouter=yes`), never values.

## 4. Vercel frontend

```powershell
cd frontend
vercel link
vercel env add VITE_API_URL production
# paste: https://neuroroute-api-<org>.koyeb.app
vercel --prod
```

`frontend/vercel.json` builds with Vite, serves `dist`, and rewrites SPA routes
to `index.html`. The client appends `/api/v1` when `VITE_API_URL` is just an
origin.

Copy the production URL, then update Koyeb:

```powershell
koyeb service update neuroroute/neuroroute `
  --env FRONTEND_URL="https://neuroroute.vercel.app"
```

Redeploy the backend if your Koyeb plan requires an explicit redeploy. Finally,
put the Vercel URL in the **Live Demo** link at the top of `README.md` and push.

## 5. Smoke test

```powershell
curl.exe https://neuroroute-api-<org>.koyeb.app/health
curl.exe -X POST https://neuroroute-api-<org>.koyeb.app/api/v1/infer `
  -H "Content-Type: application/json" `
  -d "{\"prompt\":\"What is the capital of France?\"}"
curl.exe https://neuroroute.vercel.app/
```

Expected:

- `/health` returns `200` with `database.status="ok"`.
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
| `429` from Koyeb | Free instances are small; keep the 12/min inference limit |
| Cold start > 30 s | The slim image avoids torch; LiteLLM import is warmed on startup |
| Dashboard empty | Confirm `SEED_DEMO_DATA=true` and the DB was empty on first boot |
