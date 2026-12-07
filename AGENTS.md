# AGENTS.md — Operational Rules for OpenCode AI

## 1. Project Identity

You are building **NeuroRoute**, an adaptive AI inference routing and execution system built with Python (FastAPI, LangGraph, LiteLLM, SQLAlchemy) and React (TypeScript, Tailwind CSS).

## 2. Source of Truth Hierarchy

Always read the relevant specification in `docs/` before writing code:

1. `docs/PRD.md` — Product goals and functional requirements.
2. `docs/ARCHITECTURE.md` — Folder structure, tech stack, and module boundaries.
3. `docs/DATABASE.md` — Exact database schema and column names.
4. `docs/API.md` — Exact endpoint routes and JSON payload contracts.
5. `docs/DESIGN.md` — UI colors, typography, and component layout.
6. `docs/PLAN.md` — Sequential build checklist.

## 3. Coding Standards & Rules

- **Backend:** Use Python 3.10+ type hints everywhere. Use Pydantic v2 `BaseModel` for all internal states and API schemas. Never hardcode model names or prices; always read from `backend/app/config.py`.
- **Telemetry Accuracy:** Every node execution (`estimator`, `rag`, `tool`, `llm`, `verifier`) MUST wrap execution in `time.perf_counter()` and append a structured timing record to the LangGraph state.
- **Frontend:** Use TypeScript strict types matching `docs/API.md`. Follow the dark-mode palette in `docs/DESIGN.md` strictly.
- **Workflow:** After completing any task in `docs/PLAN.md`, mark its checkbox `[x]` and append a concise summary to `CHANGELOG.md`. If you fix a recurring environment or library bug, document it in `docs/TROUBLESHOOTING.md`.
