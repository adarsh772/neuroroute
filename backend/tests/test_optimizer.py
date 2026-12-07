"""Self-optimization policy learning, planner overrides, and API tests."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import optimizer as optimizer_config
from app.core.optimizer import (
    PolicyBucket,
    PolicySnapshot,
    apply_policy_to_plan,
    get_active_policy_snapshot,
    learn_policy,
    policy_from_state_row,
    reset_optimizer_cache,
    set_active_policy_snapshot,
)
from app.db import repository
from app.db.models import Base
from app.db.session import get_session
from app.main import app
from app.schemas.trace import InferenceTraceRecord


def _record(
    *,
    tier: str,
    response_tier: str,
    passed: bool = True,
    degraded: bool = False,
    used_rag: bool = False,
    used_tools: bool = False,
    used_verifier: bool = False,
    cost: float = 0.001,
) -> InferenceTraceRecord:
    identifier = uuid.uuid4()
    return InferenceTraceRecord(
        id=str(identifier),
        request_id=str(identifier),
        created_at=datetime.now(timezone.utc),
        prompt=f"prompt {identifier}",
        complexity_tier=tier,  # type: ignore[arg-type]
        complexity_score=0.2,
        planned_pathway=["estimator", "small_llm"],
        executed_pathway=["estimator", "small_llm"],
        used_rag=used_rag,
        used_tools=used_tools,
        used_verifier=used_verifier,
        escalated=False,
        confidence_score=0.9 if passed else 0.4,
        confidence_passed=passed,
        confidence_breakdown={"score": 0.9 if passed else 0.4},
        verification={"verdict": "pass" if passed else "fail"},
        degraded=degraded,
        degradation_reasons=["provider_error"] if degraded else [],
        response_tier=response_tier,
        total_latency_ms=100.0,
        total_tokens=20,
        estimated_cost_usd=cost,
        final_response="answer",
    )


def test_learn_policy_picks_cheapest_tier_clearing_target() -> None:
    records = [
        _record(tier="easy", response_tier="small"),
        _record(tier="easy", response_tier="small"),
        # moderate small is unreliable; large is reliable.
        _record(tier="moderate", response_tier="small", passed=False),
        _record(tier="moderate", response_tier="small", passed=False),
        _record(tier="moderate", response_tier="large", used_verifier=True),
        _record(tier="moderate", response_tier="large", used_verifier=True),
        # high risk: verifier + rag are mandatory.
        _record(tier="high_risk", response_tier="large", used_rag=True),
    ]
    snapshot = learn_policy(records, min_samples=2, target_pass_rate=0.85, version=4)

    assert snapshot.version == 4
    assert snapshot.active is True
    assert set(snapshot.buckets) == {"easy", "moderate", "high_risk"}
    assert snapshot.buckets["easy"].target_tier == "small"
    assert snapshot.buckets["moderate"].target_tier == "large"
    assert snapshot.buckets["moderate"].needs_verifier is True
    assert snapshot.buckets["high_risk"].needs_rag is True
    assert snapshot.buckets["high_risk"].needs_verifier is True
    assert snapshot.buckets["easy"].min_confidence >= optimizer_config.confidence_floor
    assert snapshot.metrics["total_samples"] == 7


def test_learn_policy_ignores_degraded_answers_for_pass_rate() -> None:
    records = [
        _record(tier="easy", response_tier="small", degraded=True),
        _record(tier="easy", response_tier="small", degraded=True),
        _record(tier="easy", response_tier="large"),
    ]
    snapshot = learn_policy(records, min_samples=1, target_pass_rate=0.9)
    # small never passes, so the learner falls back to the strongest observed tier.
    assert snapshot.buckets["easy"].target_tier == "large"


def test_learn_policy_empty_records() -> None:
    snapshot = learn_policy([], version=1)
    assert snapshot.buckets == {}
    assert snapshot.metrics["total_samples"] == 0


def test_policy_from_state_row_reads_nested_and_flat_buckets() -> None:
    nested = policy_from_state_row(
        version=3,
        policy_json={
            "buckets": {
                "easy": PolicyBucket(target_tier="small", samples=4).model_dump()
            },
            "version": 3,
        },
        metrics_json={"target_pass_rate": 0.85},
    )
    assert nested.version == 3
    assert nested.buckets["easy"].target_tier == "small"
    assert nested.metrics["target_pass_rate"] == 0.85

    flat = policy_from_state_row(
        version=2,
        policy_json={"moderate": {"target_tier": "large"}},
    )
    assert flat.buckets["moderate"].target_tier == "large"


def test_apply_policy_without_active_policy_returns_none() -> None:
    reset_optimizer_cache()
    assert (
        apply_policy_to_plan(
            complexity_tier="easy",
            target_tier="medium",
            needs_rag=False,
            needs_tool=False,
            needs_verifier=False,
            confidence_threshold=0.8,
        )
        is None
    )


def test_apply_policy_overrides_and_never_downgrades_high_risk() -> None:
    snapshot = PolicySnapshot(
        version=1,
        buckets={
            "easy": PolicyBucket(
                target_tier="small",
                needs_tool=True,
                min_confidence=0.75,
            ),
            "high_risk": PolicyBucket(target_tier="small", needs_rag=False),
        },
    )
    set_active_policy_snapshot(snapshot)

    easy = apply_policy_to_plan(
        complexity_tier="easy",
        target_tier="medium",
        needs_rag=False,
        needs_tool=False,
        needs_verifier=False,
        confidence_threshold=0.8,
    )
    assert easy is not None
    assert easy["target_tier"] == "small"
    assert easy["needs_tool"] is True
    assert easy["confidence_threshold"] == 0.75
    assert easy["plan_source"] == "policy"

    high = apply_policy_to_plan(
        complexity_tier="high_risk",
        target_tier="medium",
        needs_rag=False,
        needs_tool=False,
        needs_verifier=False,
        confidence_threshold=0.8,
    )
    assert high is not None
    # Learned "small" must not undercut the static high-risk floor of "medium".
    assert high["target_tier"] == "medium"
    assert high["needs_rag"] is True
    assert high["needs_verifier"] is True


def test_apply_policy_ignores_inactive_snapshot() -> None:
    set_active_policy_snapshot(
        PolicySnapshot(version=1, active=False, buckets={"easy": PolicyBucket()})
    )
    assert (
        apply_policy_to_plan(
            complexity_tier="easy",
            target_tier="medium",
            needs_rag=False,
            needs_tool=False,
            needs_verifier=False,
            confidence_threshold=0.8,
        )
        is None
    )


def test_get_active_snapshot_roundtrip() -> None:
    snapshot = PolicySnapshot(version=2)
    set_active_policy_snapshot(snapshot)
    assert get_active_policy_snapshot() is snapshot


# ---------------------------------------------------------------------------
# Contextual bandit
# ---------------------------------------------------------------------------


def test_bandit_shifts_toward_small_when_small_keeps_passing() -> None:
    records = [
        _record(tier="easy", response_tier="small", passed=True, cost=0.0001)
        for _ in range(8)
    ]
    snapshot = learn_policy(records, min_samples=3, version=5)
    bucket = snapshot.buckets["easy"]
    assert bucket.target_tier == "small"
    assert bucket.arms["small"].n == 8
    assert bucket.arms["small"].mean > bucket.arms["medium"].mean
    assert snapshot.contexts


def test_bandit_shifts_away_from_small_when_small_keeps_failing() -> None:
    records = [
        _record(tier="moderate", response_tier="small", passed=False, cost=0.0001)
        for _ in range(6)
    ] + [
        _record(tier="moderate", response_tier="large", passed=True, cost=0.002)
        for _ in range(6)
    ]
    snapshot = learn_policy(records, min_samples=3, version=6)
    bucket = snapshot.buckets["moderate"]
    assert bucket.target_tier == "large"
    assert bucket.arms["small"].mean < bucket.arms["large"].mean
    assert bucket.bandit_choice in {None, "large"}


def test_high_risk_bandit_never_explores() -> None:
    records = [
        _record(tier="high_risk", response_tier="small", passed=True)
        for _ in range(10)
    ]
    snapshot = learn_policy(records, min_samples=3, version=7)
    bucket = snapshot.buckets["high_risk"]
    assert bucket.target_tier == "large"
    assert bucket.bandit_choice is None
    assert all(not context.explored for context in snapshot.contexts.values())


def test_policy_context_override_uses_modality_bucket() -> None:
    from app.core.optimizer import PolicyContext, context_key

    key = context_key("moderate", needs_rag=True, needs_tool=False, modality="vision")
    snapshot = PolicySnapshot(
        version=1,
        buckets={"moderate": PolicyBucket(target_tier="medium")},
        contexts={
            key: PolicyContext(
                complexity_tier="moderate",
                needs_rag=True,
                modality="vision",
                target_tier="large",
            )
        },
    )
    set_active_policy_snapshot(snapshot)
    result = apply_policy_to_plan(
        complexity_tier="moderate",
        target_tier="medium",
        needs_rag=True,
        needs_tool=False,
        needs_verifier=False,
        confidence_threshold=0.8,
        modality="vision",
    )
    assert result is not None
    assert result["target_tier"] == "large"
    assert result["plan_source"] == "policy_bandit"


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def optimizer_client(tmp_path: Path):
    db_path = tmp_path / "optimizer-test.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_path.as_posix()}", future=True
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    limiter = app.state.rate_limiter
    original_enabled = limiter.enabled
    limiter.enabled = False
    limiter.reset()

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as client:
        yield client, factory

    app.dependency_overrides.clear()
    limiter.enabled = original_enabled
    limiter.reset()
    await engine.dispose()


@pytest.mark.asyncio
async def test_policy_endpoint_empty_and_retrain(optimizer_client) -> None:
    client, factory = optimizer_client

    empty = await client.get("/api/v1/optimizer/policy")
    assert empty.status_code == 200
    assert empty.json()["active"] is False
    assert empty.json()["version"] == 0

    async with factory() as session:
        await repository.create_trace(
            session, _record(tier="easy", response_tier="small")
        )
        await repository.create_trace(
            session, _record(tier="easy", response_tier="small")
        )
        await repository.create_trace(
            session,
            _record(tier="moderate", response_tier="small", passed=False),
        )
        await session.commit()

    too_few = await client.post(
        "/api/v1/optimizer/retrain", json={"min_samples": 10}
    )
    assert too_few.status_code == 200
    body = too_few.json()
    assert body["trained"] is False
    assert body["samples_used"] == 3
    assert "need at least" in body["message"]

    retrained = await client.post(
        "/api/v1/optimizer/retrain", json={"min_samples": 2, "activate": True}
    )
    assert retrained.status_code == 200
    body = retrained.json()
    assert body["trained"] is True
    assert body["version"] == 1
    assert body["samples_used"] == 3
    assert body["policy"]["buckets"]["easy"]["target_tier"] == "small"

    policy = await client.get("/api/v1/optimizer/policy")
    assert policy.status_code == 200
    payload = policy.json()
    assert payload["active"] is True
    assert payload["version"] == 1
    assert payload["policy"]["buckets"]["easy"]["target_tier"] == "small"

    # Retraining bumps the version and deactivates the previous row.
    again = await client.post(
        "/api/v1/optimizer/retrain", json={"min_samples": 2, "activate": True}
    )
    assert again.json()["version"] == 2
    async with factory() as session:
        rows, total = await repository.list_policy_states(
            session, limit=10, offset=0
        )
    assert total == 2
    assert sum(1 for row in rows if row.active) == 1


@pytest.mark.asyncio
async def test_rollback_restores_previous_policy_version(optimizer_client) -> None:
    client, factory = optimizer_client
    async with factory() as session:
        await repository.create_policy_state(
            session,
            version=1,
            policy=PolicySnapshot(
                version=1,
                buckets={"easy": PolicyBucket(target_tier="small")},
            ).to_payload(),
            active=True,
        )
        await repository.create_policy_state(
            session,
            version=2,
            policy=PolicySnapshot(
                version=2,
                buckets={"easy": PolicyBucket(target_tier="medium")},
            ).to_payload(),
            active=True,
        )
        await session.commit()

    response = await client.post("/api/v1/optimizer/rollback", json={"version": 1})
    assert response.status_code == 200
    body = response.json()
    assert body["version"] == 1
    assert body["active"] is True
    assert body["policy"]["buckets"]["easy"]["target_tier"] == "small"

    missing = await client.post("/api/v1/optimizer/rollback", json={"version": 99})
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_retrain_respects_disabled_flag(
    optimizer_client, monkeypatch
) -> None:
    client, _ = optimizer_client
    monkeypatch.setattr(optimizer_config, "enabled", False)
    response = await client.post("/api/v1/optimizer/retrain", json={})
    assert response.status_code == 200
    body = response.json()
    assert body["trained"] is False
    assert "disabled" in body["message"]


@pytest.mark.asyncio
async def test_calibration_endpoint_reports_ece(optimizer_client) -> None:
    client, factory = optimizer_client
    async with factory() as session:
        await repository.create_trace(
            session, _record(tier="easy", response_tier="small", passed=True)
        )
        await repository.create_trace(
            session, _record(tier="moderate", response_tier="large", passed=False)
        )
        await session.commit()

    response = await client.get("/api/v1/calibration?bins=10")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total_requests"] == 2
    assert payload["bins"] == 10
    assert payload["ece"] > 0
    assert len(payload["curve"]) == 10
