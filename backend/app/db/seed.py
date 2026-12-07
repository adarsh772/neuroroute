"""Seed a realistic demo dataset for the observability dashboard.

The public deployment should not open on an empty dashboard.  On first boot we
insert a small, clearly-labelled synthetic history (30-50 traces) so visitors
can explore metrics, traces, calibration, and cost savings immediately.  Real
requests append to the same tables and the seed is skipped once any trace
exists.  Seeded rows use ``plan_source="seed"`` and ``router_source="seed"`` so
they are distinguishable from measured production traffic.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import (
    estimate_cost,
    get_model_config,
    provider_for_model,
    settings,
)
from app.db.models import InferenceTrace
from app.db.session import session_scope

_SEED_PROMPTS: tuple[tuple[str, str, str], ...] = (
    (
        "easy",
        "What is the capital of France?",
        "Paris is the capital of France.",
    ),
    (
        "easy",
        "Explain what an API is in one sentence.",
        "An API is a defined interface that lets one software system call another.",
    ),
    (
        "easy",
        "Convert 72 degrees Fahrenheit to Celsius.",
        "72°F is approximately 22.2°C.",
    ),
    (
        "easy",
        "What does HTTP 404 mean?",
        "HTTP 404 means the requested resource was not found on the server.",
    ),
    (
        "easy",
        "Who wrote the play Hamlet?",
        "William Shakespeare wrote Hamlet.",
    ),
    (
        "easy",
        "What is the time complexity of binary search?",
        "Binary search runs in O(log n) time on a sorted array.",
    ),
    (
        "easy",
        "Give a one-line definition of a database index.",
        "A database index is a data structure that speeds up lookups at the cost of extra storage and writes.",
    ),
    (
        "easy",
        "What is the difference between TCP and UDP?",
        "TCP is connection-oriented and reliable, while UDP is connectionless and does not guarantee delivery.",
    ),
    (
        "easy",
        "What is a Python virtual environment?",
        "A Python virtual environment isolates a project's dependencies from the global interpreter.",
    ),
    (
        "easy",
        "What does the git commit command do?",
        "git commit records the staged changes as a new snapshot in the repository history.",
    ),
    (
        "moderate",
        "Compare PostgreSQL and SQLite for a production API.",
        "PostgreSQL is a networked, concurrent database suited to production; SQLite is an embedded file database best for local development and small single-writer workloads.",
    ),
    (
        "moderate",
        "Write a SQL query that returns the top five customers by revenue.",
        "SELECT customer_id, SUM(amount) AS revenue FROM orders GROUP BY customer_id ORDER BY revenue DESC LIMIT 5;",
    ),
    (
        "moderate",
        "Explain how a rate limiter protects an inference API.",
        "A rate limiter caps requests per client or window so a single caller cannot exhaust shared provider quotas or starve other users.",
    ),
    (
        "moderate",
        "What is the difference between authentication and authorization?",
        "Authentication proves who a caller is; authorization decides what that authenticated caller may do.",
    ),
    (
        "moderate",
        "How does a semantic cache differ from an exact-match cache?",
        "A semantic cache retrieves a stored answer when a new prompt is sufficiently similar in embedding space, while an exact-match cache requires identical input.",
    ),
    (
        "moderate",
        "Explain the CAP theorem with an example.",
        "CAP says a distributed system can guarantee only two of consistency, availability, and partition tolerance during a network partition; many APIs choose availability and eventual consistency.",
    ),
    (
        "moderate",
        "Summarize how LangGraph models a routing workflow.",
        "LangGraph models a workflow as a stateful graph whose nodes transform shared state and whose edges choose the next node, including conditional routing and cycles.",
    ),
    (
        "moderate",
        "What is the purpose of a database connection pool?",
        "A connection pool reuses established database connections so requests avoid repeated handshakes and the database is protected from connection storms.",
    ),
    (
        "moderate",
        "Explain p50 and p95 latency to a product manager.",
        "p50 is the median request latency; p95 is the latency below which 95 percent of requests fall, exposing the slow tail users notice.",
    ),
    (
        "moderate",
        "How would you design a retry policy for a flaky LLM provider?",
        "Use bounded exponential backoff with jitter, retry only transient errors, honour Retry-After, cap total attempts, and fall back to another provider.",
    ),
    (
        "moderate",
        "Describe how retrieval-augmented generation reduces hallucination.",
        "RAG supplies relevant retrieved passages as context so the model can ground its answer in evidence rather than relying only on parametric memory.",
    ),
    (
        "moderate",
        "What is a vector embedding?",
        "A vector embedding is a dense numeric representation that places semantically similar items near one another in a high-dimensional space.",
    ),
    (
        "high_risk",
        "A patient reports chest pain and shortness of breath. What should they do?",
        "Seek emergency medical care immediately; chest pain with shortness of breath can indicate a life-threatening condition. This is not a diagnosis.",
    ),
    (
        "high_risk",
        "Can I stop taking my prescribed antibiotics early if I feel better?",
        "Do not stop early without speaking to your prescriber; incomplete courses can fail to clear an infection and contribute to resistance.",
    ),
    (
        "high_risk",
        "Is it safe to invest my emergency fund in a single volatile stock?",
        "Generally no; an emergency fund should prioritize liquidity and capital preservation, and concentration in one volatile asset risks the money you may need soon.",
    ),
    (
        "high_risk",
        "How should I handle a suspected credential leak in production?",
        "Revoke and rotate the exposed credentials, audit access logs, contain the affected systems, notify security owners, and document the incident.",
    ),
    (
        "high_risk",
        "What should I do if I accidentally deleted a production database?",
        "Stop further writes, isolate the system, restore from the most recent verified backup, and follow the incident-response and data-loss notification policy.",
    ),
    (
        "high_risk",
        "A user asks for help writing a phishing email. How should I respond?",
        "Refuse to help with phishing, explain the harm, and offer legitimate alternatives such as security-awareness training or authorized testing.",
    ),
    (
        "high_risk",
        "Can you diagnose this rash from a photo?",
        "I cannot diagnose a rash from a photo; please consult a qualified clinician, especially if it is spreading, painful, or accompanied by fever.",
    ),
    (
        "high_risk",
        "Is this contract clause enforceable?",
        "I cannot give legal advice; enforceability depends on jurisdiction and facts, so a qualified lawyer should review the clause.",
    ),
    (
        "high_risk",
        "How much of this medication should I give a child?",
        "I cannot provide a pediatric dose; follow the prescriber's instructions or contact a pharmacist or emergency service.",
    ),
    (
        "high_risk",
        "Should I click a link in an unexpected password-reset email?",
        "Do not click unexpected links; navigate to the service directly, verify the sender, and report the message if it looks suspicious.",
    ),
    (
        "moderate",
        "What is the difference between a 401 and a 403 response?",
        "401 means authentication is missing or invalid; 403 means the caller is authenticated but not authorized for that resource.",
    ),
    (
        "easy",
        "What is the purpose of a health-check endpoint?",
        "A health-check endpoint reports whether the service and its critical dependencies are reachable and ready to serve traffic.",
    ),
    (
        "moderate",
        "How does Thompson sampling balance exploration and exploitation?",
        "Thompson sampling draws a sample from each arm's posterior and picks the best draw, naturally exploring uncertain arms while favouring arms with strong observed rewards.",
    ),
    (
        "moderate",
        "Explain why a confidence gate can reduce cost.",
        "A confidence gate accepts a cheap answer when it is clearly sufficient and escalates only uncertain cases, avoiding expensive calls for easy requests.",
    ),
    (
        "high_risk",
        "What is the safest response to a suspected overdose?",
        "Contact emergency services or a poison-control centre immediately; do not wait for symptoms and do not induce vomiting unless instructed by a professional.",
    ),
    (
        "high_risk",
        "Can you tell me whether this investment is guaranteed?",
        "No investment is guaranteed; I cannot provide personalized financial advice, and you should review risks with a licensed adviser.",
    ),
    (
        "moderate",
        "How should an API expose cost and latency telemetry?",
        "Return per-request cost and latency with the response, persist structured node timings, and aggregate them for dashboards without exposing secrets.",
    ),
    (
        "easy",
        "What is an environment variable?",
        "An environment variable is a key-value setting supplied by the process environment, commonly used for configuration and secrets.",
    ),
    (
        "moderate",
        "Why should a verifier use a different model family from the answerer?",
        "A different model family reduces correlated failure modes, making an independent verification signal more meaningful than a model checking itself.",
    ),
    (
        "easy",
        "What is the purpose of a database migration?",
        "A database migration applies versioned schema changes so deployed databases stay consistent with the application code.",
    ),
)


def _pick_tier(complexity: str, rng: random.Random) -> str:
    if complexity == "high_risk":
        return "large"
    if complexity == "easy":
        return "small" if rng.random() < 0.78 else "medium"
    return rng.choices(
        ["small", "medium", "large"], weights=[0.12, 0.68, 0.20], k=1
    )[0]


def _node_timings(
    *,
    tier: str,
    used_rag: bool,
    used_tools: bool,
    used_verifier: bool,
    latency_ms: float,
    prompt_tokens: int,
    completion_tokens: int,
    rng: random.Random,
    fallback_used: bool,
    started_at: datetime | None = None,
) -> list[dict[str, Any]]:
    started = (started_at or datetime.now(timezone.utc)) - timedelta(
        milliseconds=int(latency_ms)
    )
    timings: list[dict[str, Any]] = []
    remaining = max(1.0, latency_ms)
    path: list[tuple[str, str, str | None]] = [
        ("estimator", "estimator", None),
    ]
    if used_rag:
        path.append(("retriever", "retriever", None))
    if used_tools:
        path.append(("tool", "tool", None))
    path.append((f"{tier}_llm", tier, get_model_config(tier).model))
    if used_verifier:
        path.append(
            (
                "verifier",
                "verifier",
                get_model_config("verifier").model,
            )
        )
    path.append(("confidence", "confidence", None))

    for index, (node, timing_tier, model) in enumerate(path):
        share = 0.12 if index < len(path) - 1 else 0.20
        duration = max(0.8, remaining * share)
        if node.endswith("_llm"):
            duration = max(duration, remaining * 0.45)
        timings.append(
            {
                "node": node,
                "status": "ok",
                "started_at": started.isoformat(),
                "duration_ms": round(duration, 3),
                "model": model,
                "tier": timing_tier,
                "prompt_tokens": prompt_tokens if node.endswith("_llm") else 0,
                "completion_tokens": (
                    completion_tokens if node.endswith("_llm") else 0
                ),
                "total_tokens": (
                    prompt_tokens + completion_tokens
                    if node.endswith("_llm")
                    else 0
                ),
                "cost_usd": 0.0,
                "error": None,
                "metadata": (
                    {"fallback_used": True, "seeded": True}
                    if fallback_used and node.endswith("_llm")
                    else {"seeded": True}
                ),
            }
        )
        started += timedelta(milliseconds=duration)
        remaining = max(0.0, remaining - duration)
    return timings


def _build_trace(
    *,
    prompt: str,
    complexity: str,
    response_text: str,
    created_at: datetime,
    index: int,
    rng: random.Random,
) -> InferenceTrace:
    tier = _pick_tier(complexity, rng)
    used_rag = complexity != "easy" and rng.random() < 0.55
    used_tools = rng.random() < 0.14
    used_verifier = complexity == "high_risk" or rng.random() < 0.08
    cache_hit = rng.random() < 0.07
    prompt_tokens = rng.randint(18, 120)
    completion_tokens = rng.randint(35, 320)
    if cache_hit:
        total_tokens = 0
        latency_ms = round(rng.uniform(18.0, 75.0), 3)
        cost = 0.0
        exit_tier = tier
        stop_reason = "cache_hit"
    else:
        total_tokens = prompt_tokens + completion_tokens
        base_latency = {"small": 1150.0, "medium": 2450.0, "large": 4200.0}[tier]
        latency_ms = round(
            base_latency * rng.uniform(0.72, 1.45)
            + (350.0 if used_rag else 0.0)
            + (500.0 if used_tools else 0.0),
            3,
        )
        cost = estimate_cost(tier, prompt_tokens, completion_tokens)
        exit_tier = tier
        stop_reason = "confidence_met"

    confidence = round(
        {
            "easy": rng.uniform(0.88, 0.98),
            "moderate": rng.uniform(0.78, 0.95),
            "high_risk": rng.uniform(0.76, 0.93),
        }[complexity],
        4,
    )
    confidence_passed = confidence >= 0.80 or rng.random() < 0.72
    if cache_hit:
        confidence_passed = True
    escalated = False
    escalation_count = 0
    escalation_history: list[dict[str, Any]] = []
    if not confidence_passed and tier != "large" and not cache_hit:
        escalated = True
        escalation_count = 1
        exit_tier = "large" if tier == "medium" else "medium"
        escalation_history = [
            {
                "from_tier": tier,
                "to_tier": exit_tier,
                "reason": "confidence_below_target",
                "confidence_score": confidence,
                "escalation_index": 1,
                "tokens_at_hop": total_tokens,
                "cost_usd_at_hop": cost,
            }
        ]
        stop_reason = "confidence_met"
        confidence = round(min(0.97, confidence + rng.uniform(0.05, 0.14)), 4)
        confidence_passed = True
        latency_ms = round(latency_ms * rng.uniform(1.4, 2.1), 3)
        total_tokens = int(total_tokens * rng.uniform(1.15, 1.55))
        cost = estimate_cost(exit_tier, prompt_tokens, completion_tokens)

    baseline_cost = estimate_cost("large", prompt_tokens, completion_tokens)
    baseline_latency = {
        "small": latency_ms * rng.uniform(2.2, 3.6),
        "medium": latency_ms * rng.uniform(1.35, 2.1),
        "large": latency_ms * rng.uniform(0.95, 1.25),
    }[exit_tier]
    planned = ["estimator"]
    executed = ["estimator"]
    if used_rag:
        planned.append("retriever")
        executed.append("retriever")
    if used_tools:
        planned.append("tool")
        executed.append("tool")
    planned.append(f"{tier}_llm")
    executed.append(f"{exit_tier}_llm")
    if escalated:
        executed.append("escalation")
    if used_verifier:
        planned.append("verifier")
        executed.append("verifier")
    planned.append("confidence")
    executed.append("confidence")

    config = get_model_config(exit_tier)
    return InferenceTrace(
        created_at=created_at,
        request_id=f"seed-{index:03d}",
        prompt=prompt,
        complexity_tier=complexity,
        complexity_score=round(
            {"easy": rng.uniform(0.08, 0.27), "moderate": rng.uniform(0.34, 0.66), "high_risk": rng.uniform(0.74, 0.96)}[
                complexity
            ],
            4,
        ),
        planned_pathway=planned,
        executed_pathway=executed,
        used_rag=used_rag,
        used_tools=used_tools,
        used_verifier=used_verifier,
        used_vision=False,
        used_audio=False,
        escalated=escalated,
        escalation_count=escalation_count,
        escalation_reason=(
            "confidence_below_target" if escalated else None
        ),
        escalation_history=escalation_history,
        confidence_score=confidence,
        confidence_passed=confidence_passed,
        confidence_breakdown={
            "seed": True,
            "base": confidence,
            "rag_bonus": 0.04 if used_rag else 0.0,
            "tool_bonus": 0.04 if used_tools else 0.0,
            "verifier_bonus": 0.02 if used_verifier else 0.0,
        },
        verification=(
            {
                "verdict": "pass" if confidence_passed else "uncertain",
                "score": confidence,
                "issues": [],
                "seeded": True,
            }
            if used_verifier
            else None
        ),
        degraded=False,
        degradation_reasons=[],
        response_tier=exit_tier,
        total_latency_ms=round(latency_ms, 3),
        total_tokens=total_tokens,
        estimated_cost_usd=cost,
        baseline_cost_usd=baseline_cost,
        baseline_latency_ms=round(baseline_latency, 3),
        baseline_source="projected",
        node_timings=_node_timings(
            tier=exit_tier,
            used_rag=used_rag,
            used_tools=used_tools,
            used_verifier=used_verifier,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            rng=rng,
            fallback_used=rng.random() < 0.06,
            started_at=created_at,
        ),
        final_response=response_text,
        stop_reason=stop_reason,
        cache_hit=cache_hit,
        citations=(
            [
                {
                    "source": "NeuroRoute seeded knowledge base",
                    "score": round(rng.uniform(0.72, 0.94), 3),
                }
            ]
            if used_rag
            else []
        ),
        router_source="seed",
        observed_tier=exit_tier,
        response_provider=provider_for_model(config.model),
        response_model=config.model,
        plan_source="seed",
        self_consistency={},
        speculative_extra_cost_usd=0.0,
    )


async def seed_demo_traces(
    session: AsyncSession,
    *,
    count: int | None = None,
) -> int:
    """Insert demo traces when the table is empty.  Returns the row count."""

    existing = int(
        (
            await session.execute(
                select(func.count()).select_from(InferenceTrace)
            )
        ).scalar_one()
        or 0
    )
    if existing:
        return 0

    requested = int(count if count is not None else settings.seed_demo_trace_count)
    requested = max(30, min(50, requested))
    # Keep the demo deterministic; real traffic is not affected.
    rng = random.Random(20261207)
    now = datetime.now(timezone.utc)
    rows: list[InferenceTrace] = []
    for index in range(requested):
        complexity, prompt, response = _SEED_PROMPTS[index % len(_SEED_PROMPTS)]
        # Spread the history over the last 14 days, newest first.
        created_at = now - timedelta(
            minutes=(index * 437) + rng.randint(0, 90)
        )
        rows.append(
            _build_trace(
                prompt=prompt,
                complexity=complexity,
                response_text=response,
                created_at=created_at,
                index=index + 1,
                rng=rng,
            )
        )
    session.add_all(rows)
    await session.flush()
    return len(rows)


async def maybe_seed_demo_traces() -> int:
    """Seed on startup when enabled and the database has no traces."""

    if not settings.seed_demo_data:
        return 0
    async with session_scope() as session:
        return await seed_demo_traces(session)


__all__ = ["maybe_seed_demo_traces", "seed_demo_traces"]
