"""Measured fixed-pipeline baselines and savings calculations.

``measured`` is the default.  A baseline is one real call to a fixed tier with
no retrieval, tools, verifier, escalation or routing, run with
``time.perf_counter`` around the provider call and real token usage from the
provider response.

Two fixed pipelines are supported:

* ``fixed-large`` -- the conventional "Input -> Large Model -> Output" pipeline.
* ``fixed-small`` -- a cheap but weaker "Input -> Small Model -> Output" pipeline.

``projected`` remains available only as an explicit opt-out and is always
labelled "estimated".  Results are cached by prompt hash + tier so repeated
benchmark runs do not burn free-tier quota.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import baseline, estimate_cost, get_model_config
from app.nodes.models import build_messages, call_model

BaselineMode = Literal["projected", "measured"]


class BaselineMetrics(BaseModel):
    """One fixed-pipeline comparison measurement or projection."""

    mode: BaselineMode
    model: str
    tier: str = "large"
    label: str = "fixed-large"
    latency_ms: float = Field(default=0.0, ge=0.0)
    cost_usd: float = Field(default=0.0, ge=0.0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    final_response: str | None = None
    cached: bool = False


class SavingsMetrics(BaseModel):
    """Adaptive-vs-fixed savings in absolute and percentage terms."""

    cost_savings_usd: float = 0.0
    cost_savings_pct: float = 0.0
    latency_savings_ms: float = 0.0
    latency_savings_pct: float = 0.0


def estimate_tokens(text: str | None) -> int:
    """Cheap token estimate used for projections and fallbacks."""

    if not text:
        return 0
    return max(1, len(str(text)) // 4)


def _pct_saved(baseline_value: float, adaptive_value: float) -> float:
    if baseline_value <= 0:
        return 0.0
    return round((baseline_value - adaptive_value) / baseline_value * 100.0, 4)


def projected_baseline(
    prompt: str,
    final_response: str,
    *,
    completion_tokens: int | None = None,
    tier: str | None = None,
) -> BaselineMetrics:
    """Project the cost/latency of a fixed pipeline (explicit opt-out)."""

    active_tier = tier or baseline.tier
    config = get_model_config(active_tier)
    prompt_tokens = estimate_tokens(prompt)
    if completion_tokens is None:
        completion_tokens = estimate_tokens(final_response)
    completion_tokens = max(0, int(completion_tokens))
    return BaselineMetrics(
        mode="projected",
        model=config.model,
        tier=active_tier,
        label=f"fixed-{active_tier} (estimated)",
        latency_ms=float(config.typical_latency_ms),
        cost_usd=estimate_cost(active_tier, prompt_tokens, completion_tokens),
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )


def baseline_from_state(state: Mapping[str, Any]) -> BaselineMetrics:
    """Build the default projected baseline from a completed graph state."""

    return projected_baseline(
        str(state.get("prompt") or ""),
        str(state.get("final_response") or ""),
    )


_CACHE: dict[str, tuple[float, BaselineMetrics]] = {}
_LOCKS: dict[int, asyncio.Lock] = {}


def clear_baseline_cache() -> None:
    """Clear the measured-baseline cache (used by tests and demos)."""

    _CACHE.clear()
    _LOCKS.clear()


def _cache_key(prompt: str, tier: str) -> str:
    payload = f"{tier}:{prompt}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _current_loop_lock() -> asyncio.Lock:
    """Return a per-event-loop lock so measured calls are sequential."""

    loop_id = id(asyncio.get_running_loop())
    lock = _LOCKS.get(loop_id)
    if lock is None:
        lock = asyncio.Lock()
        _LOCKS[loop_id] = lock
    return lock


async def measured_fixed(
    prompt: str,
    *,
    tier: str | None = None,
    timeout_s: float | None = None,
    label: str | None = None,
) -> BaselineMetrics:
    """Measure one fixed-tier call with a TTL cache keyed by prompt + tier."""

    active_tier = tier or baseline.tier
    key = _cache_key(prompt, active_tier)

    async with _current_loop_lock():
        now = time.monotonic()
        cached = _CACHE.get(key)
        if cached is not None and cached[0] > now:
            return cached[1].model_copy(update={"cached": True})

        config = get_model_config(active_tier)
        started = time.perf_counter()
        result = await call_model(
            active_tier,
            build_messages({"prompt": prompt}, active_tier),
            timeout_s=timeout_s or baseline.measured_timeout_s,
            max_retries=0,
            logprobs=False,
        )
        wall_clock_ms = (time.perf_counter() - started) * 1000.0
        metrics = BaselineMetrics(
            mode="measured",
            model=result.model,
            tier=active_tier,
            label=label or f"fixed-{active_tier}",
            latency_ms=wall_clock_ms,
            cost_usd=result.cost_usd,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            final_response=result.text,
        )
        ttl = float(baseline.measured_cache_ttl_s)
        if ttl > 0:
            _CACHE[key] = (now + ttl, metrics)
        return metrics


async def measured_baseline(
    prompt: str,
    *,
    timeout_s: float | None = None,
) -> BaselineMetrics:
    """Measure the conventional fixed-large baseline."""

    return await measured_fixed(
        prompt,
        tier=baseline.tier,
        timeout_s=timeout_s,
        label="fixed-large",
    )


async def measured_small_baseline(
    prompt: str,
    *,
    timeout_s: float | None = None,
) -> BaselineMetrics:
    """Measure the cheap-but-weak fixed-small baseline."""

    return await measured_fixed(
        prompt,
        tier=baseline.small_tier,
        timeout_s=timeout_s,
        label="fixed-small",
    )


def compute_savings(
    *,
    adaptive_cost_usd: float,
    baseline_cost_usd: float,
    adaptive_latency_ms: float,
    baseline_latency_ms: float,
) -> SavingsMetrics:
    """Compare adaptive and fixed measurements."""

    return SavingsMetrics(
        cost_savings_usd=round(
            float(baseline_cost_usd) - float(adaptive_cost_usd), 8
        ),
        cost_savings_pct=_pct_saved(
            float(baseline_cost_usd), float(adaptive_cost_usd)
        ),
        latency_savings_ms=round(
            float(baseline_latency_ms) - float(adaptive_latency_ms), 4
        ),
        latency_savings_pct=_pct_saved(
            float(baseline_latency_ms), float(adaptive_latency_ms)
        ),
    )


def percentile(values: list[float], p: float) -> float:
    """Linear-interpolated percentile without a numpy dependency."""

    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return round(ordered[0], 4)
    rank = max(0.0, min(1.0, p / 100.0)) * (len(ordered) - 1)
    lower = int(rank)
    upper = min(len(ordered) - 1, lower + 1)
    fraction = rank - lower
    return round(
        ordered[lower] + (ordered[upper] - ordered[lower]) * fraction, 4
    )


__all__ = [
    "BaselineMetrics",
    "BaselineMode",
    "SavingsMetrics",
    "baseline_from_state",
    "clear_baseline_cache",
    "compute_savings",
    "estimate_tokens",
    "measured_baseline",
    "measured_fixed",
    "measured_small_baseline",
    "percentile",
    "projected_baseline",
]
