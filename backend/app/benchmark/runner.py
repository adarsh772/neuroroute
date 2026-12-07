"""Fixed-vs-adaptive benchmark runner with real accuracy scoring.

The runner executes three arms for every prompt:

* **adaptive** -- the full NeuroRoute graph (routing, RAG, tools, verifier).
* **fixed-large** -- a single large-tier call with no routing or augmentation.
* **fixed-small** -- a single small-tier call, the cheap-but-weaker baseline.

Cost and latency are real wall-clock measurements in ``measured`` mode.  In the
explicit ``projected`` opt-out the baselines are estimated, the fixed answers
are reused from the adaptive arm (so accuracy retention is honestly 100% by
construction), and every row is labelled ``estimated``.

Accuracy is scored with :mod:`app.benchmark.scoring`: a deterministic keyword
score, a blind LLM judge from a different model family, and their combination.
Router quality, latency percentiles, calibration, and ablations are reported
alongside the headline numbers.
"""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.benchmark.dataset import (
    BenchmarkPrompt,
    get_benchmark_prompts,
)
from app.benchmark.scoring import (
    AccuracyScore,
    calibration_report,
    keyword_score,
    score_answer,
)
from app.config import baseline as baseline_config
from app.config import benchmark as benchmark_config
from app.core.metrics import (
    BaselineMetrics,
    BaselineMode,
    compute_savings,
    measured_baseline,
    measured_small_baseline,
    percentile,
    projected_baseline,
)
from app.db import repository
from app.db.session import session_scope
from app.schemas.api import BenchmarkPromptResult, BenchmarkRunResponse
from app.services.inference import run_inference

logger = logging.getLogger(__name__)


def _average(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _pct(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return round(100.0 * numerator / denominator, 4)


def _retention(adaptive_accuracy: float, fixed_accuracy: float) -> float:
    """Adaptive accuracy as a percentage of the fixed-large baseline.

    When the fixed baseline scores zero (for example a keyless degraded run),
    retention is 100% if the adaptive arm did at least as well, avoiding a
    meaningless division by zero.
    """

    if fixed_accuracy > 0:
        return round(100.0 * adaptive_accuracy / fixed_accuracy, 4)
    return 100.0 if adaptive_accuracy >= fixed_accuracy else 0.0


def _empty_score() -> AccuracyScore:
    return AccuracyScore(
        keyword=0.0,
        judge=0.0,
        combined=0.0,
        judge_available=False,
        rationale="scoring failed",
    )


async def _safe_score(
    item: BenchmarkPrompt,
    answer: str,
    *,
    answering_model: str | None = None,
    use_judge: bool = True,
) -> AccuracyScore:
    """Score an answer without ever letting a judge failure abort a run."""

    try:
        return await score_answer(
            item,
            answer,
            answering_model=answering_model,
            use_judge=use_judge,
        )
    except Exception as exc:  # defensive: scoring must never crash a benchmark
        logger.info("Scoring failed for %s: %s", item.id, exc)
        return _empty_score()


async def _safe_measured(
    prompt: str,
    *,
    tier: str,
    label: str,
    fallback_answer: str,
) -> tuple[BaselineMetrics, bool]:
    """Measure a fixed tier, falling back to a projection on provider failure."""

    try:
        if tier == baseline_config.tier:
            metrics = await measured_baseline(prompt)
        elif tier == baseline_config.small_tier:
            metrics = await measured_small_baseline(prompt)
        else:
            from app.core.metrics import measured_fixed

            metrics = await measured_fixed(prompt, tier=tier, label=label)
        return metrics, True
    except Exception as exc:  # provider unavailable / timeout / rate limit
        logger.info(
            "Measured %s baseline unavailable for %r: %s", label, prompt[:60], exc
        )
        projected = projected_baseline(prompt, fallback_answer, tier=tier)
        return projected.model_copy(update={"label": f"{label} (estimated)"}), False


async def _run_prompts(
    prompts: list[BenchmarkPrompt],
    *,
    baseline_mode: BaselineMode,
    persist_traces: bool,
    session: AsyncSession | None,
    score_fixed_small: bool = False,
    resume_results: dict[str, BenchmarkPromptResult] | None = None,
    on_result: Callable[[BenchmarkPromptResult], None] | None = None,
    min_interval_s: float = 0.0,
) -> tuple[list[BenchmarkPromptResult], dict[str, float], bool]:
    """Run every prompt across the three arms.

    Returns the per-prompt results, aggregate accuracy values, and whether
    every measured baseline call actually succeeded.
    """

    results: list[BenchmarkPromptResult] = []
    adaptive_accuracy: list[float] = []
    fixed_large_accuracy: list[float] = []
    fixed_small_accuracy: list[float] = []
    measured_ok = True

    for item in prompts:
        if resume_results and item.id in resume_results:
            existing = resume_results[item.id]
            results.append(existing)
            adaptive_accuracy.append(existing.combined_accuracy)
            fixed_large_accuracy.append(existing.combined_accuracy)
            fixed_small_accuracy.append(existing.combined_accuracy)
            if on_result is not None:
                on_result(existing)
            continue

        adaptive = await run_inference(
            item.prompt,
            session=session,
            persist=persist_traces,
            use_cache=False,
        )
        adaptive_answer = adaptive.final_response or ""
        adaptive_score = await _safe_score(
            item,
            adaptive_answer,
            answering_model=adaptive.response_model,
        )

        if baseline_mode == "measured":
            large, large_ok = await _safe_measured(
                item.prompt,
                tier=baseline_config.tier,
                label="fixed-large",
                fallback_answer=adaptive_answer,
            )
            small, small_ok = await _safe_measured(
                item.prompt,
                tier=baseline_config.small_tier,
                label="fixed-small",
                fallback_answer=adaptive_answer,
            )
            measured_ok = measured_ok and large_ok and small_ok

            large_score = await _safe_score(
                item,
                large.final_response or adaptive_answer,
                use_judge=True,
            )
            if score_fixed_small:
                small_score = await _safe_score(
                    item,
                    small.final_response or adaptive_answer,
                    use_judge=False,
                )
            else:
                small_keyword = keyword_score(
                    small.final_response or adaptive_answer,
                    item.expected_keywords,
                )[0]
                small_score = AccuracyScore(
                    keyword=small_keyword,
                    judge=small_keyword,
                    combined=small_keyword,
                    judge_available=False,
                    rationale="keyword-only fixed-small score",
                )
        else:
            projected_large = projected_baseline(
                item.prompt, adaptive_answer, tier=baseline_config.tier
            )
            projected_small = projected_baseline(
                item.prompt, adaptive_answer, tier=baseline_config.small_tier
            )
            large = projected_large
            small = projected_small
            # The projected fixed arm reuses the adaptive answer, so its
            # accuracy is identical by construction; only cost/latency differ.
            large_score = adaptive_score
            small_score = AccuracyScore(
                keyword=adaptive_score.keyword,
                judge=adaptive_score.judge,
                combined=adaptive_score.combined,
                judge_available=adaptive_score.judge_available,
                rationale="projected fixed-small reuses adaptive answer",
            )

        correct = adaptive_score.combined >= benchmark_config.correct_threshold
        router_correct = (
            item.expected_tier is not None
            and str(adaptive.complexity_tier) == str(item.expected_tier)
        )
        observed_tier = adaptive.observed_tier or adaptive.response_tier

        results.append(
            BenchmarkPromptResult(
                prompt_id=item.id,
                category=item.category,
                split=item.split,
                prompt=item.prompt,
                expected_tier=item.expected_tier,
                observed_tier=observed_tier,
                router_correct=router_correct,
                requires_tool=item.requires_tool,
                requires_rag=item.requires_rag,
                used_tool=bool(adaptive.used_tools),
                used_rag=bool(adaptive.used_rag),
                adaptive_cost_usd=adaptive.estimated_cost_usd,
                baseline_cost_usd=large.cost_usd,
                adaptive_latency_ms=adaptive.total_latency_ms,
                baseline_latency_ms=large.latency_ms,
                confidence_score=adaptive.confidence_score,
                confidence_passed=adaptive.confidence_passed,
                degraded=adaptive.degraded,
                escalated=adaptive.escalated,
                stop_reason=adaptive.stop_reason,
                cache_hit=adaptive.cache_hit,
                keyword_accuracy=adaptive_score.keyword,
                judge_accuracy=adaptive_score.judge,
                combined_accuracy=adaptive_score.combined,
                judge_available=adaptive_score.judge_available,
                correct=correct,
                trace_id=adaptive.id,
                response_model=adaptive.response_model,
                response_tier=adaptive.response_tier,
            )
        )
        adaptive_accuracy.append(adaptive_score.combined)
        fixed_large_accuracy.append(large_score.combined)
        fixed_small_accuracy.append(small_score.combined)
        if on_result is not None:
            on_result(results[-1])
        if min_interval_s > 0:
            await asyncio.sleep(min_interval_s)

    aggregates = {
        "adaptive_accuracy": _average(adaptive_accuracy),
        "fixed_large_accuracy": _average(fixed_large_accuracy),
        "fixed_small_accuracy": _average(fixed_small_accuracy),
    }
    return results, aggregates, measured_ok


async def _run_no_augmentation_ablation(
    prompts: list[BenchmarkPrompt],
) -> dict[str, float]:
    """Run a small-model-only arm to measure the value of augmentation."""

    accuracies: list[float] = []
    costs: list[float] = []
    for item in prompts:
        try:
            record = await run_inference(
                item.prompt,
                force_pathway=["estimator", "small_llm", "confidence"],
                persist=False,
                use_cache=False,
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.info("Ablation arm failed for %s: %s", item.id, exc)
            accuracies.append(0.0)
            continue
        score = await _safe_score(
            item,
            record.final_response or "",
            answering_model=record.response_model,
        )
        accuracies.append(score.combined)
        costs.append(record.estimated_cost_usd)
    return {
        "sample_size": len(prompts),
        "accuracy_pct": round(_average(accuracies) * 100.0, 4),
        "avg_cost_usd": round(_average(costs), 8),
    }


async def run_benchmark(
    *,
    run_name: str,
    baseline_mode: BaselineMode | None = None,
    prompt_ids: list[str] | None = None,
    persist_traces: bool | None = None,
    include_ablations: bool | None = None,
    include_adversarial: bool = True,
    session: AsyncSession | None = None,
    resume_results: dict[str, BenchmarkPromptResult] | None = None,
    on_result: Callable[[BenchmarkPromptResult], None] | None = None,
    min_interval_s: float = 0.0,
) -> BenchmarkRunResponse:
    """Run the benchmark suite sequentially and persist one summary row."""

    prompts = get_benchmark_prompts(prompt_ids)
    if not prompt_ids and not include_adversarial:
        prompts = [item for item in prompts if item.split != "adversarial"]
    if len(prompts) > benchmark_config.max_prompts:
        raise ValueError(
            f"benchmark is limited to {benchmark_config.max_prompts} prompts"
        )

    mode: BaselineMode = baseline_mode or benchmark_config.default_baseline_mode
    should_persist = (
        benchmark_config.persist_traces
        if persist_traces is None
        else persist_traces
    )
    run_ablations = (
        benchmark_config.ablations_enabled
        if include_ablations is None
        else include_ablations
    )

    async def _execute(active_session: AsyncSession | None) -> BenchmarkRunResponse:
        results, aggregates, measured_ok = await _run_prompts(
            prompts,
            baseline_mode=mode,
            persist_traces=should_persist,
            session=active_session,
            resume_results=resume_results,
            on_result=on_result,
            min_interval_s=min_interval_s,
        )
        dataset_size = len(results)
        fixed_total = round(sum(item.baseline_cost_usd for item in results), 8)
        adaptive_total = round(
            sum(item.adaptive_cost_usd for item in results), 8
        )
        fixed_latencies = [item.baseline_latency_ms for item in results]
        adaptive_latencies = [item.adaptive_latency_ms for item in results]
        fixed_avg_latency = _average(fixed_latencies)
        adaptive_avg_latency = _average(adaptive_latencies)

        adaptive_accuracy = aggregates["adaptive_accuracy"]
        fixed_large_accuracy = aggregates["fixed_large_accuracy"]
        fixed_small_accuracy = aggregates["fixed_small_accuracy"]
        adaptive_accuracy_pct = round(adaptive_accuracy * 100.0, 4)
        fixed_large_accuracy_pct = round(fixed_large_accuracy * 100.0, 4)
        fixed_small_accuracy_pct = round(fixed_small_accuracy * 100.0, 4)
        accuracy_retention = _retention(
            adaptive_accuracy, fixed_large_accuracy
        )

        router_accuracy = _average(
            [1.0 if item.router_correct else 0.0 for item in results]
        )
        escalation_rate = _average(
            [1.0 if item.escalated else 0.0 for item in results]
        )
        cache_hit_rate = _average(
            [1.0 if item.cache_hit else 0.0 for item in results]
        )
        fallback_events = sum(1 for item in results if item.degraded)
        tier_distribution = dict(
            Counter(str(item.expected_tier or "unknown") for item in results)
        )
        observed_distribution = dict(
            Counter(str(item.observed_tier or "unknown") for item in results)
        )
        calibration = calibration_report(
            [
                (item.confidence_score, 1.0 if item.correct else 0.0)
                for item in results
            ]
        )

        savings = compute_savings(
            adaptive_cost_usd=adaptive_total,
            baseline_cost_usd=fixed_total,
            adaptive_latency_ms=adaptive_avg_latency,
            baseline_latency_ms=fixed_avg_latency,
        )

        ablations: dict[str, object] = {
            "adaptive": {
                "accuracy_pct": adaptive_accuracy_pct,
                "avg_cost_usd": round(_average([i.adaptive_cost_usd for i in results]), 8),
            },
            "fixed_large": {
                "accuracy_pct": fixed_large_accuracy_pct,
                "avg_cost_usd": round(_average([i.baseline_cost_usd for i in results]), 8),
            },
            "fixed_small": {
                "accuracy_pct": fixed_small_accuracy_pct,
            },
            "routing_gain": {
                "accuracy_pct": round(
                    adaptive_accuracy_pct - fixed_small_accuracy_pct, 4
                ),
                "cost_delta_usd": round(
                    _average([i.adaptive_cost_usd for i in results])
                    - _average([i.baseline_cost_usd for i in results]),
                    8,
                ),
            },
        }
        if run_ablations and prompts:
            ablations["no_augmentation"] = await _run_no_augmentation_ablation(
                prompts
            )

        summary = {
            "baseline_mode": mode,
            "measured": mode == "measured" and measured_ok,
            "fixed_answers": (
                "measured" if mode == "measured" else "reused_adaptive"
            ),
            "scoring": {
                "keyword": True,
                "judge": benchmark_config.judge_enabled,
                "combined": "0.5*keyword + 0.5*judge",
                "correct_threshold": benchmark_config.correct_threshold,
            },
            "prompt_ids": [item.id for item in prompts],
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "dataset_size": dataset_size,
            "adaptive_accuracy_pct": adaptive_accuracy_pct,
            "fixed_large_accuracy_pct": fixed_large_accuracy_pct,
            "fixed_small_accuracy_pct": fixed_small_accuracy_pct,
            "router_accuracy_pct": round(router_accuracy * 100.0, 4),
            "escalation_rate": round(escalation_rate, 6),
            "cache_hit_rate": round(cache_hit_rate, 6),
            "fallback_events": fallback_events,
            "tier_distribution": tier_distribution,
            "observed_distribution": observed_distribution,
            "pricing_note": (
                "cost = equivalent list price; actual billed cost on free "
                "tiers = $0"
            ),
        }

        if active_session is None:
            async with session_scope() as own_session:
                row = await repository.create_benchmark_run(
                    own_session,
                    run_name=run_name,
                    dataset_size=dataset_size,
                    fixed_avg_latency_ms=fixed_avg_latency,
                    adaptive_avg_latency_ms=adaptive_avg_latency,
                    fixed_total_cost_usd=fixed_total,
                    adaptive_total_cost_usd=adaptive_total,
                    accuracy_retention_pct=accuracy_retention,
                    summary_json=summary,
                    adaptive_accuracy_pct=adaptive_accuracy_pct,
                    fixed_large_accuracy_pct=fixed_large_accuracy_pct,
                    fixed_small_accuracy_pct=fixed_small_accuracy_pct,
                    measured=bool(summary["measured"]),
                )
                await own_session.commit()
                await own_session.refresh(row)
                run_id = str(row.id)
                created_at = row.created_at
        else:
            row = await repository.create_benchmark_run(
                active_session,
                run_name=run_name,
                dataset_size=dataset_size,
                fixed_avg_latency_ms=fixed_avg_latency,
                adaptive_avg_latency_ms=adaptive_avg_latency,
                fixed_total_cost_usd=fixed_total,
                adaptive_total_cost_usd=adaptive_total,
                accuracy_retention_pct=accuracy_retention,
                summary_json=summary,
                adaptive_accuracy_pct=adaptive_accuracy_pct,
                fixed_large_accuracy_pct=fixed_large_accuracy_pct,
                fixed_small_accuracy_pct=fixed_small_accuracy_pct,
                measured=bool(summary["measured"]),
            )
            await active_session.commit()
            await active_session.refresh(row)
            run_id = str(row.id)
            created_at = row.created_at

        return BenchmarkRunResponse(
            run_id=run_id,
            run_name=run_name,
            created_at=created_at,
            dataset_size=dataset_size,
            baseline_mode=mode,
            measured=bool(summary["measured"]),
            fixed_avg_latency_ms=fixed_avg_latency,
            adaptive_avg_latency_ms=adaptive_avg_latency,
            fixed_p50_latency_ms=percentile(fixed_latencies, 50),
            fixed_p95_latency_ms=percentile(fixed_latencies, 95),
            adaptive_p50_latency_ms=percentile(adaptive_latencies, 50),
            adaptive_p95_latency_ms=percentile(adaptive_latencies, 95),
            fixed_total_cost_usd=fixed_total,
            adaptive_total_cost_usd=adaptive_total,
            cost_savings_usd=savings.cost_savings_usd,
            cost_savings_pct=savings.cost_savings_pct,
            latency_savings_ms=savings.latency_savings_ms,
            latency_savings_pct=savings.latency_savings_pct,
            accuracy_retention_pct=accuracy_retention,
            adaptive_accuracy_pct=adaptive_accuracy_pct,
            fixed_large_accuracy_pct=fixed_large_accuracy_pct,
            fixed_small_accuracy_pct=fixed_small_accuracy_pct,
            router_accuracy_pct=round(router_accuracy * 100.0, 4),
            escalation_rate=round(escalation_rate, 6),
            cache_hit_rate=round(cache_hit_rate, 6),
            fallback_events=fallback_events,
            tier_distribution=tier_distribution,
            calibration=calibration,
            ablations=ablations,
            results=results,
            summary=summary,
        )

    if session is not None:
        return await _execute(session)
    return await _execute(None)


__all__ = ["run_benchmark"]
