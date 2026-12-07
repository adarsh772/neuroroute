"""Closed-loop self-optimization policy learning.

The optimizer reads persisted traces and learns a **contextual bandit** policy
per routing bucket (complexity tier x needs_rag x needs_tool x modality).  Each
bucket has three arms (starting tiers ``small``, ``medium``, ``large``) with
Beta posteriors.  A reward is 1 when the answer passed the confidence gate and
(where a judge/combined accuracy is available) accuracy cleared the configured
threshold; otherwise 0.  A small cost/latency penalty is subtracted before the
arm is selected.

Safety rails
------------
* high-risk buckets never explore and always keep the static safe tier;
* an arm is only allowed to override the static policy after ``min_samples``;
* exploration is capped by ``OPTIMIZER_BANDIT_MAX_EXPLORATION_RATE``;
* the planner still allows escalation after a failed gate regardless of policy.

The resulting *policy* is versioned and persisted as ``policy_state``; the
planner consults the active policy for its starting target tier and
augmentation flags, so measured outcomes feed back into future routing.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.config import benchmark as benchmark_config
from app.config import optimizer as optimizer_config

logger = logging.getLogger(__name__)

_BUCKETS = ("easy", "moderate", "high_risk")
_TIERS = ("small", "medium", "large")
_TIER_RANK = {"small": 1, "medium": 2, "large": 3}
_STATIC_TIER = {"easy": "small", "moderate": "medium", "high_risk": "large"}
# A learned arm may only replace the static policy when its posterior mean is
# within this margin of the best observed arm.  This prevents a lucky Thompson
# draw from silently degrading quality.
_QUALITY_GUARD = 0.05


def _tier_rank(tier: str | None) -> int:
    """Local copy of the tier ranking to avoid importing ``app.graph`` here.

    Importing ``app.graph.state`` would execute the package ``__init__``, which
    eagerly imports the workflow/nodes and re-enters this module (circular
    import).  The mapping is tiny and stable, so it is duplicated deliberately.
    """

    return _TIER_RANK.get(str(tier or ""), 0)


def _field(record: Any, name: str, default: Any = None) -> Any:
    """Read a field from either a mapping or a pydantic model record."""

    if isinstance(record, Mapping):
        return record.get(name, default)
    return getattr(record, name, default)


def context_key(
    complexity_tier: str,
    *,
    needs_rag: bool = False,
    needs_tool: bool = False,
    modality: str = "text",
) -> str:
    """Stable key for one contextual-bandit bucket."""

    return (
        f"{complexity_tier}|rag={int(bool(needs_rag))}"
        f"|tool={int(bool(needs_tool))}|modality={modality or 'text'}"
    )


class ArmStats(BaseModel):
    """Beta posterior plus observed cost/latency for one starting tier."""

    alpha: float = 1.0
    beta: float = 1.0
    n: int = 0
    successes: int = 0
    failures: int = 0
    avg_cost_usd: float = 0.0
    avg_latency_ms: float = 0.0
    mean: float = 0.5

    @property
    def posterior_mean(self) -> float:
        return round(self.alpha / max(self.alpha + self.beta, 1e-9), 6)

    def refresh_mean(self) -> "ArmStats":
        self.mean = self.posterior_mean
        return self


class PolicyBucket(BaseModel):
    """Learned routing decision for one complexity bucket."""

    target_tier: str = "medium"
    needs_rag: bool = False
    needs_tool: bool = False
    needs_verifier: bool = False
    min_confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    samples: int = 0
    pass_rate: float = 0.0
    # Contextual-bandit audit trail.  Defaults keep old snapshots valid.
    static_tier: str | None = None
    bandit_choice: str | None = None
    arms: dict[str, ArmStats] = Field(default_factory=dict)


class PolicyContext(BaseModel):
    """One contextual-bandit bucket and its arm posteriors."""

    complexity_tier: str
    needs_rag: bool = False
    needs_tool: bool = False
    modality: str = "text"
    target_tier: str = "medium"
    static_tier: str = "medium"
    samples: int = 0
    pass_rate: float = 0.0
    explored: bool = False
    arms: dict[str, ArmStats] = Field(default_factory=dict)


class PolicySnapshot(BaseModel):
    """A complete, versioned routing policy."""

    version: int = 1
    active: bool = True
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    buckets: dict[str, PolicyBucket] = Field(default_factory=dict)
    contexts: dict[str, PolicyContext] = Field(default_factory=dict)
    bandit: bool = True
    parent_version: int | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def _pass_rate(records: list[Mapping[str, Any]]) -> float:
    if not records:
        return 0.0
    passed = sum(
        1
        for record in records
        if bool(_field(record, "confidence_passed")) and not bool(_field(record, "degraded"))
    )
    return round(passed / len(records), 4)


def _avg_cost(records: list[Mapping[str, Any]]) -> float:
    if not records:
        return 0.0
    total = sum(float(_field(record, "estimated_cost_usd", 0.0) or 0.0) for record in records)
    return round(total / len(records), 8)


def _avg_latency(records: list[Mapping[str, Any]]) -> float:
    if not records:
        return 0.0
    total = sum(float(_field(record, "total_latency_ms", 0.0) or 0.0) for record in records)
    return round(total / len(records), 4)


def _starting_tier(record: Any) -> str:
    """Best-effort starting tier.

    Persisted traces expose the tier that answered; the planned pathway is a
    fallback for older rows that predate ``response_tier``.
    """

    tier = str(
        _field(record, "response_tier")
        or _field(record, "observed_tier")
        or ""
    )
    if tier in _TIERS:
        return tier
    pathway = _field(record, "planned_pathway", []) or []
    if isinstance(pathway, (list, tuple)):
        for node in pathway:
            if node == "small_llm":
                return "small"
            if node == "medium_llm":
                return "medium"
            if node == "large_llm":
                return "large"
    return "medium"


def _modality(record: Any) -> str:
    if bool(_field(record, "used_vision")):
        return "vision"
    if bool(_field(record, "used_audio")):
        return "audio"
    return "text"


def _reward(record: Any) -> float:
    """1 when the gate passed and measured accuracy cleared the threshold."""

    if not bool(_field(record, "confidence_passed")) or bool(_field(record, "degraded")):
        return 0.0
    combined = _field(record, "combined_accuracy")
    if combined is not None:
        try:
            return 1.0 if float(combined) >= benchmark_config.correct_threshold else 0.0
        except (TypeError, ValueError):
            pass
    return 1.0


def _arms_for(
    records: list[Mapping[str, Any]],
    by_tier: Mapping[str, list[Mapping[str, Any]]],
    *,
    target_pass_rate: float,
) -> dict[str, ArmStats]:
    """Build Beta posteriors for every arm, initialised from the static target."""

    prior_strength = max(0.0, optimizer_config.bandit_prior_strength)
    alpha_prior = 1.0 + prior_strength * target_pass_rate
    beta_prior = 1.0 + prior_strength * (1.0 - target_pass_rate)
    arms: dict[str, ArmStats] = {}
    for tier in _TIERS:
        tier_records = by_tier.get(tier, [])
        successes = sum(1 for record in tier_records if _reward(record) >= 1.0)
        failures = len(tier_records) - successes
        stats = ArmStats(
            alpha=round(alpha_prior + successes, 6),
            beta=round(beta_prior + failures, 6),
            n=len(tier_records),
            successes=successes,
            failures=failures,
            avg_cost_usd=_avg_cost(tier_records),
            avg_latency_ms=_avg_latency(tier_records),
        )
        arms[tier] = stats.refresh_mean()
    return arms


def _arm_score(
    tier: str,
    arms: Mapping[str, ArmStats],
    *,
    max_cost: float,
    max_latency: float,
) -> float:
    stats = arms[tier]
    cost_term = (
        optimizer_config.bandit_cost_weight * (stats.avg_cost_usd / max_cost)
        if max_cost > 0
        else 0.0
    )
    latency_term = (
        optimizer_config.bandit_latency_weight * (stats.avg_latency_ms / max_latency)
        if max_latency > 0
        else 0.0
    )
    return stats.posterior_mean - cost_term - latency_term


def select_bandit_tier(
    arms: Mapping[str, ArmStats],
    *,
    static_tier: str,
    samples: int,
    high_risk: bool = False,
    seed: int | str | None = None,
) -> tuple[str, bool]:
    """Pick a starting tier with Thompson sampling and safety rails.

    Returns ``(tier, explored)``.  ``explored`` is True when the choice differs
    from the static tier.  The function is deterministic for a given seed, which
    keeps tests and saved policies reproducible.
    """

    if (
        not optimizer_config.bandit_enabled
        or high_risk
        or samples < max(1, optimizer_config.min_samples)
    ):
        return static_tier, False

    candidates = [tier for tier in _TIERS if arms.get(tier) and arms[tier].n > 0]
    if not candidates:
        return static_tier, False

    max_cost = max(arms[tier].avg_cost_usd for tier in candidates)
    max_latency = max(arms[tier].avg_latency_ms for tier in candidates)
    best_mean = max(arms[tier].posterior_mean for tier in candidates)
    rng = random.Random(str(seed if seed is not None else "neuroroute-bandit"))

    scored: dict[str, float] = {}
    for tier in candidates:
        sample = rng.betavariate(
            max(arms[tier].alpha, 1e-6), max(arms[tier].beta, 1e-6)
        )
        penalty = _arm_score(
            tier, arms, max_cost=max_cost, max_latency=max_latency
        ) - arms[tier].posterior_mean
        scored[tier] = sample + penalty

    # Cap exploration: mostly exploit, occasionally draw a different near-best
    # arm.  The quality guard makes a lucky low-quality draw harmless.
    explore_rate = min(
        max(0.0, optimizer_config.exploration_rate),
        max(0.0, optimizer_config.bandit_max_exploration_rate),
    )
    near_best = [
        tier for tier in candidates if arms[tier].posterior_mean >= best_mean - 0.10
    ]
    if len(near_best) > 1 and rng.random() < explore_rate:
        choice = rng.choice(near_best)
    else:
        choice = max(scored, key=scored.get)

    if arms[choice].posterior_mean < best_mean - _QUALITY_GUARD:
        choice = max(candidates, key=lambda tier: arms[tier].posterior_mean)

    return choice, choice != static_tier


def learn_policy(
    records: Iterable[Mapping[str, Any]],
    *,
    min_samples: int | None = None,
    target_pass_rate: float | None = None,
    version: int | None = None,
    parent_version: int | None = None,
) -> PolicySnapshot:
    """Learn a contextual-bandit policy snapshot from persisted trace records."""

    minimum = optimizer_config.min_samples if min_samples is None else max(1, min_samples)
    target = (
        optimizer_config.target_pass_rate
        if target_pass_rate is None
        else max(0.0, min(1.0, target_pass_rate))
    )

    grouped: dict[str, list[Mapping[str, Any]]] = {bucket: [] for bucket in _BUCKETS}
    context_grouped: dict[str, list[Mapping[str, Any]]] = {}
    for record in records:
        bucket = str(_field(record, "complexity_tier") or "moderate")
        if bucket not in grouped:
            bucket = "moderate"
        grouped[bucket].append(record)
        key = context_key(
            bucket,
            needs_rag=bool(_field(record, "used_rag")),
            needs_tool=bool(_field(record, "used_tools")),
            modality=_modality(record),
        )
        context_grouped.setdefault(key, []).append(record)

    buckets: dict[str, PolicyBucket] = {}
    for bucket, items in grouped.items():
        if not items:
            continue
        by_tier: dict[str, list[Mapping[str, Any]]] = {}
        for record in items:
            tier = _starting_tier(record)
            by_tier.setdefault(tier, []).append(record)

        static_tier = _STATIC_TIER.get(bucket, "medium")
        static_pass = _pass_rate(by_tier.get(static_tier, items))
        # Keep the historical "cheapest observed tier that clears target"
        # behaviour as the static prior for non-high-risk buckets.
        if bucket != "high_risk":
            for tier in _TIERS:
                tier_records = by_tier.get(tier)
                if not tier_records:
                    continue
                rate = _pass_rate(tier_records)
                if rate >= target:
                    static_tier = tier
                    static_pass = rate
                    break
            else:
                observed = [tier for tier in _TIERS if by_tier.get(tier)]
                static_tier = observed[-1] if observed else static_tier
                static_pass = _pass_rate(by_tier.get(static_tier, items))

        arms = _arms_for(items, by_tier, target_pass_rate=target)
        chosen, explored = select_bandit_tier(
            arms,
            static_tier=static_tier,
            samples=len(items),
            high_risk=bucket == "high_risk",
            seed=f"bucket:{bucket}:{version or 1}",
        )
        if bucket == "high_risk":
            chosen = "large"
            explored = False

        selected = by_tier.get(chosen, items)
        needs_tool = (
            sum(1 for record in selected if _field(record, "used_tools")) / len(selected)
            >= 0.5
        )
        needs_rag = (
            sum(1 for record in selected if _field(record, "used_rag")) / len(selected)
            >= 0.5
        )
        needs_verifier = (
            bucket == "high_risk"
            or sum(1 for record in selected if _field(record, "used_verifier"))
            / len(selected)
            >= 0.5
        )

        if len(items) >= minimum:
            confidence_floor = optimizer_config.confidence_floor
            confidence_ceiling = optimizer_config.confidence_ceiling
            min_confidence = max(
                confidence_floor,
                min(confidence_ceiling, static_pass if static_pass > 0 else confidence_floor),
            )
        else:
            min_confidence = optimizer_config.confidence_floor

        buckets[bucket] = PolicyBucket(
            target_tier=chosen,
            needs_rag=bool(needs_rag) or bucket == "high_risk",
            needs_tool=bool(needs_tool),
            needs_verifier=bool(needs_verifier),
            min_confidence=round(min_confidence, 4),
            samples=len(items),
            pass_rate=round(static_pass, 4),
            static_tier=static_tier,
            bandit_choice=chosen if explored else None,
            arms=arms,
        )

    contexts: dict[str, PolicyContext] = {}
    for key, items in context_grouped.items():
        bucket = key.split("|", 1)[0]
        by_tier: dict[str, list[Mapping[str, Any]]] = {}
        for record in items:
            by_tier.setdefault(_starting_tier(record), []).append(record)
        static_tier = _STATIC_TIER.get(bucket, "medium")
        if bucket != "high_risk":
            for tier in _TIERS:
                tier_records = by_tier.get(tier)
                if tier_records and _pass_rate(tier_records) >= target:
                    static_tier = tier
                    break
            else:
                observed = [tier for tier in _TIERS if by_tier.get(tier)]
                static_tier = observed[-1] if observed else static_tier
        arms = _arms_for(items, by_tier, target_pass_rate=target)
        chosen, explored = select_bandit_tier(
            arms,
            static_tier=static_tier,
            samples=len(items),
            high_risk=bucket == "high_risk",
            seed=f"context:{key}:{version or 1}",
        )
        if bucket == "high_risk":
            chosen, explored = "large", False
        contexts[key] = PolicyContext(
            complexity_tier=bucket,
            needs_rag="rag=1" in key,
            needs_tool="tool=1" in key,
            modality=key.rsplit("modality=", 1)[-1],
            target_tier=chosen,
            static_tier=static_tier,
            samples=len(items),
            pass_rate=round(_pass_rate(items), 4),
            explored=explored,
            arms=arms,
        )

    learned = int(version if version is not None else optimizer_config.policy_version)
    metrics = {
        "target_pass_rate": target,
        "min_samples": minimum,
        "total_samples": sum(len(items) for items in grouped.values()),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "bandit": bool(optimizer_config.bandit_enabled),
        "contexts": len(contexts),
        "exploration_rate": optimizer_config.exploration_rate,
    }
    return PolicySnapshot(
        version=max(1, learned),
        active=True,
        buckets=buckets,
        contexts=contexts,
        bandit=bool(optimizer_config.bandit_enabled),
        parent_version=parent_version,
        metrics=metrics,
    )


def policy_from_state_row(
    *,
    version: int,
    policy_json: Mapping[str, Any],
    metrics_json: Mapping[str, Any] | None = None,
    created_at: datetime | None = None,
    active: bool = True,
) -> PolicySnapshot:
    """Rebuild a snapshot from a persisted ``policy_state`` row."""

    buckets_raw = policy_json.get("buckets") if isinstance(policy_json, Mapping) else None
    buckets: dict[str, PolicyBucket] = {}
    if isinstance(buckets_raw, Mapping):
        for name, payload in buckets_raw.items():
            try:
                buckets[str(name)] = PolicyBucket.model_validate(payload)
            except Exception:
                continue
    if not buckets:
        # Some rows store the buckets directly in ``policy_json``.
        for name in _BUCKETS:
            payload = policy_json.get(name) if isinstance(policy_json, Mapping) else None
            if isinstance(payload, Mapping):
                try:
                    buckets[name] = PolicyBucket.model_validate(payload)
                except Exception:
                    continue

    contexts: dict[str, PolicyContext] = {}
    contexts_raw = (
        policy_json.get("contexts") if isinstance(policy_json, Mapping) else None
    )
    if isinstance(contexts_raw, Mapping):
        for key, payload in contexts_raw.items():
            try:
                contexts[str(key)] = PolicyContext.model_validate(payload)
            except Exception:
                continue

    return PolicySnapshot(
        version=int(version),
        active=active,
        created_at=created_at or datetime.now(timezone.utc),
        buckets=buckets,
        contexts=contexts,
        bandit=bool(policy_json.get("bandit", True))
        if isinstance(policy_json, Mapping)
        else True,
        parent_version=(
            policy_json.get("parent_version")
            if isinstance(policy_json, Mapping)
            else None
        ),
        metrics=dict(metrics_json or {}),
    )


# ---------------------------------------------------------------------------
# Process-wide active policy cache (the planner has no DB session)
# ---------------------------------------------------------------------------

_ACTIVE_POLICY: PolicySnapshot | None = None


def get_active_policy_snapshot() -> PolicySnapshot | None:
    return _ACTIVE_POLICY


def set_active_policy_snapshot(policy: PolicySnapshot | None) -> None:
    global _ACTIVE_POLICY
    _ACTIVE_POLICY = policy


def reset_optimizer_cache() -> None:
    set_active_policy_snapshot(None)


def apply_policy_to_plan(
    *,
    complexity_tier: str,
    target_tier: str,
    needs_rag: bool,
    needs_tool: bool,
    needs_verifier: bool,
    confidence_threshold: float,
    modality: str = "text",
) -> dict[str, Any] | None:
    """Return planner overrides for a bucket, or ``None`` when no policy applies."""

    policy = _ACTIVE_POLICY
    if policy is None or not policy.active:
        return None
    bucket = policy.buckets.get(str(complexity_tier))
    context = policy.contexts.get(
        context_key(
            str(complexity_tier),
            needs_rag=needs_rag,
            needs_tool=needs_tool,
            modality=modality,
        )
    )
    if bucket is None and context is None:
        return None

    # Never downgrade high-risk requests below the static safety floor.
    resolved_tier = (
        context.target_tier
        if context is not None
        else (bucket.target_tier if bucket is not None else target_tier)
    )
    if complexity_tier == "high_risk" and _tier_rank(resolved_tier) < _tier_rank(target_tier):
        resolved_tier = target_tier

    bucket_rag = bucket.needs_rag if bucket is not None else False
    bucket_tool = bucket.needs_tool if bucket is not None else False
    bucket_verifier = bucket.needs_verifier if bucket is not None else False
    bucket_confidence = bucket.min_confidence if bucket is not None else confidence_threshold

    return {
        "target_tier": resolved_tier,
        "needs_rag": bool(needs_rag or bucket_rag or complexity_tier == "high_risk"),
        "needs_tool": bool(needs_tool or bucket_tool),
        "needs_verifier": bool(
            needs_verifier or bucket_verifier or complexity_tier == "high_risk"
        ),
        "confidence_threshold": round(float(bucket_confidence or confidence_threshold), 4),
        "plan_source": "policy_bandit" if context is not None and policy.bandit else "policy",
    }


__all__ = [
    "ArmStats",
    "PolicyBucket",
    "PolicyContext",
    "PolicySnapshot",
    "apply_policy_to_plan",
    "context_key",
    "get_active_policy_snapshot",
    "learn_policy",
    "policy_from_state_row",
    "reset_optimizer_cache",
    "select_bandit_tier",
    "set_active_policy_snapshot",
]
