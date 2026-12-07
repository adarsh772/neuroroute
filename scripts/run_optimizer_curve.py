#!/usr/bin/env python
"""Run the contextual-bandit optimizer curve.

Each round runs every non-high-risk benchmark prompt with the active bandit
policy, records measured outcomes, then retrains the policy from the newly
persisted traces.  The JSON output is the evidence the Optimizer page charts.

    python scripts/run_optimizer_curve.py --rounds 4
    python scripts/run_optimizer_curve.py --rounds 2 --mode projected
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.benchmark.dataset import get_benchmark_prompts  # noqa: E402
from app.benchmark.runner import run_benchmark  # noqa: E402
from app.config import benchmark as benchmark_config  # noqa: E402
from app.core.optimizer import (  # noqa: E402
    learn_policy,
    reset_optimizer_cache,
    set_active_policy_snapshot,
)
from app.db import repository  # noqa: E402
from app.db.session import dispose_db, init_db, session_scope  # noqa: E402

_CHEAPEST = {"easy": "small", "moderate": "medium", "high_risk": "large"}


def _round_row(round_index: int, result) -> dict[str, object]:
    total = max(1, result.dataset_size)
    cheapest = sum(
        1
        for item in result.results
        if item.expected_tier
        and item.observed_tier == _CHEAPEST.get(str(item.expected_tier))
    )
    return {
        "round": round_index,
        "requests": result.dataset_size,
        "avg_cost_usd": round(result.adaptive_total_cost_usd / total, 8),
        "accuracy_pct": result.adaptive_accuracy_pct,
        "fixed_large_accuracy_pct": result.fixed_large_accuracy_pct,
        "escalation_rate": result.escalation_rate,
        "cheapest_sufficient_rate": round(cheapest / total, 4),
        "router_accuracy_pct": result.router_accuracy_pct,
        "measured": result.measured,
        "baseline_mode": result.baseline_mode,
    }


async def _run(args: argparse.Namespace) -> int:
    prompts = [
        item
        for item in get_benchmark_prompts()
        if item.category in {"easy", "moderate"} and item.split == "core"
    ]
    prompt_ids = [item.id for item in prompts]
    rounds: list[dict[str, object]] = []
    previous_version: int | None = None
    reset_optimizer_cache()

    await init_db()
    try:
        for index in range(1, args.rounds + 1):
            async with session_scope() as session:
                result = await run_benchmark(
                    run_name=f"optimizer-curve-round-{index}",
                    baseline_mode=args.mode,
                    prompt_ids=prompt_ids,
                    persist_traces=True,
                    include_ablations=False,
                    include_adversarial=False,
                    session=session,
                )
                rounds.append(_round_row(index, result))

                records = await repository.recent_trace_records(session, limit=4000)
                version = (previous_version or 0) + 1
                snapshot = learn_policy(
                    records,
                    min_samples=args.min_samples,
                    version=version,
                    parent_version=previous_version,
                )
                row = await repository.create_policy_state(
                    session,
                    version=snapshot.version,
                    policy=snapshot.to_payload(),
                    metrics=snapshot.metrics,
                    active=True,
                )
                await session.commit()
                snapshot = snapshot.model_copy(
                    update={"active": True, "created_at": row.created_at}
                )
                set_active_policy_snapshot(snapshot)
                previous_version = snapshot.version
            print(
                f"round {index}: cost/request ${rounds[-1]['avg_cost_usd']:.6f} "
                f"accuracy {rounds[-1]['accuracy_pct']:.2f}% "
                f"cheapest {rounds[-1]['cheapest_sufficient_rate'] * 100:.1f}%"
            )
    finally:
        await dispose_db()

    out_dir = BACKEND_ROOT / "eval_results"
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"optimizer_curve_{timestamp}.json"
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": args.mode,
        "rounds_requested": args.rounds,
        "prompt_count": len(prompt_ids),
        "prompt_ids": prompt_ids,
        "min_samples": args.min_samples,
        "rounds": rounds,
        "before": rounds[0] if rounds else {},
        "after": rounds[-1] if rounds else {},
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {path}")
    if len(rounds) >= 2:
        cost_ok = rounds[-1]["avg_cost_usd"] <= rounds[0]["avg_cost_usd"]
        accuracy_ok = (
            float(rounds[-1]["accuracy_pct"])
            >= float(rounds[0]["accuracy_pct"]) - 3.0
        )
        print(
            f"last-round cost <= first: {cost_ok}; accuracy within 3 points: "
            f"{accuracy_ok}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=4)
    parser.add_argument(
        "--mode",
        choices=("measured", "projected"),
        default=benchmark_config.default_baseline_mode,
    )
    parser.add_argument(
        "--min-samples", type=int, default=3, help="minimum samples before an arm overrides"
    )
    args = parser.parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except Exception as exc:
        print(f"Optimizer curve failed: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
