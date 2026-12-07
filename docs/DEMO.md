# NeuroRoute — 3-Minute Demo Script

## Before the clock starts

1. `python scripts/check_models.py --live` — confirm every tier is `ok` and the verifier family differs from the answering tiers.
2. Start the backend and frontend (see [`SETUP.md`](SETUP.md)).
3. Open `http://localhost:5173`.
4. Keep `docs/RESULTS.md` and the Optimizer page in adjacent tabs.

> Screenshot placeholder: landing / Playground with the Run demo button visible. Add a real screenshot after a local run; do not fabricate one.

## 0:00–0:30 — The problem

“Most AI products send every request to one large model. That is simple, but it overpays for easy prompts and still needs a separate safety story for high-risk ones. NeuroRoute builds the cheapest sufficient pathway per request, then learns from the measured outcome.”

Point at the README architecture diagram:

`Input → Estimator → Planner (policy/bandit) → Vision/Audio? → Retriever? → Tool? → LLM tier → Verifier? → Confidence → Escalation gate → Finalize`

## 0:30–1:30 — Playground → Run demo

Click **Playground → Run demo**. Five cards appear:

1. **Easy** — capital-of-France prompt; target ~120 ms; small tier; green/red latency badge.
2. **Moderate + RAG** — documentation question; citations and retriever node.
3. **Moderate + calculator** — arithmetic tool call; tool node in the pathway.
4. **High-risk** — medical prompt; verifier node, confidence gate, escalation path if the gate fails.
5. **Vision** — sample image from `frontend/public/demo/sample.png`; vision node.

For each card, point out: pathway graph, `stop_reason`, latency vs target (green/red), equivalent cost, provider/model, and escalation badge when present.

> Screenshot placeholder: the five demo cards with one green and one red latency badge. Replace with a real screenshot after running the demo.

## 1:30–2:15 — Compare + Optimizer

1. Open **Compare**, paste a moderate prompt, click **Run fixed vs adaptive**.
2. Point at the winner badges: cheaper / faster / benchmark-scored accuracy, and the **measured** vs **projected** label.
3. Open **Optimizer**:
   - per-bucket arm table: `mean · n` for small/medium/large;
   - optimization curve: cost/request and accuracy across rounds;
   - before/after table;
   - rollback input: restore a previous version by number.
4. If no curve exists, show the empty state and the exact command:
   `python scripts/run_optimizer_curve.py --rounds 4`.

> Screenshot placeholder: Optimizer curve with cost falling and accuracy holding. Replace with a real screenshot from a local run.

## 2:15–2:45 — Evidence

Open `docs/RESULTS.md` and the auto-synced README block. State the real numbers from the latest measured JSON:

- dataset size and mode (`quick` 15 or `full` 53);
- adaptive vs fixed-large vs fixed-small accuracy;
- cost savings and accuracy retention;
- p50/p95 latency;
- router accuracy, escalation rate, cache hit rate, fallback events, ECE;
- ablation table.

Say explicitly: “Every number here is copied from `backend/eval_results/results-*.json` by the script. Nothing is estimated.”

## 2:45–3:00 — Close

“NeuroRoute is not a prompt wrapper. It is a measured routing engine: a graph that adapts the pathway, a confidence gate that escalates, and a contextual bandit that turns traces into a versioned policy — with safety rails for high-risk traffic.”

## Provider-down fallback

If a hosted provider is rate-limited or down during the demo:

1. Open the **Health** page; confirm which provider is degraded.
2. Fall back to a prompt that routes to an available tier (the fallback chain is printed by `check_models.py`).
3. If all hosted providers are down, run the **projected** compare mode and say: “This mode is explicitly labelled projected; the measured results in `docs/RESULTS.md` came from the earlier live run.”
4. Never invent a live latency or accuracy number. Point at the saved JSON instead.

## Reset between demos

```powershell
Remove-Item backend\neuroroute.db -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force backend\data -ErrorAction SilentlyContinue
```

The next backend start recreates the schema and seeds the knowledge base. Do not delete `backend/.env`.
