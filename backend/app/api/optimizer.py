"""Self-optimization: learn and expose routing policies from measured traces."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.config import optimizer as optimizer_config
from app.core.optimizer import (
    PolicySnapshot,
    get_active_policy_snapshot,
    learn_policy,
    policy_from_state_row,
    set_active_policy_snapshot,
)
from app.db import repository
from app.schemas.api import (
    OptimizerCurveResponse,
    PolicyResponse,
    RetrainRequest,
    RetrainResponse,
    RollbackRequest,
)

_EVAL_RESULTS = Path(__file__).resolve().parents[2] / "eval_results"
_CURVE_COMMAND = "python scripts/run_optimizer_curve.py --rounds 4"

router = APIRouter()

_MAX_TRAINING_RECORDS = 2000


def _default_policy_metrics() -> dict[str, object]:
    return {
        "min_samples": optimizer_config.min_samples,
        "target_pass_rate": optimizer_config.target_pass_rate,
        "total_samples": 0,
        "buckets": 0,
    }


def _merged_metrics(metrics: dict | None = None) -> dict:
    return {**_default_policy_metrics(), **(metrics or {})}


def _to_response(snapshot: PolicySnapshot) -> PolicyResponse:
    return PolicyResponse(
        version=snapshot.version,
        active=snapshot.active,
        created_at=snapshot.created_at,
        policy=snapshot.to_payload(),
        metrics=_merged_metrics(snapshot.metrics),
    )


async def load_active_policy(session: AsyncSession) -> PolicySnapshot | None:
    """Load the newest active policy from the database into the process cache."""

    row = await repository.get_active_policy(session)
    if row is None:
        return None
    snapshot = policy_from_state_row(
        version=row.version,
        policy_json=row.policy_json,
        metrics_json=row.metrics_json,
        created_at=row.created_at,
        active=row.active,
    )
    set_active_policy_snapshot(snapshot)
    return snapshot


@router.get(
    "/optimizer/policy",
    response_model=PolicyResponse,
    summary="Get the active self-optimization policy",
)
async def get_policy(
    session: AsyncSession = Depends(get_session),
) -> PolicyResponse:
    snapshot = await load_active_policy(session)
    if snapshot is not None:
        return _to_response(snapshot)
    cached = get_active_policy_snapshot()
    if cached is not None:
        return _to_response(cached)
    return PolicyResponse(
        version=0,
        active=False,
        policy={},
        metrics=_merged_metrics(),
    )


@router.post(
    "/optimizer/retrain",
    response_model=RetrainResponse,
    summary="Learn a new routing policy from persisted traces",
)
async def retrain_policy(
    payload: RetrainRequest,
    session: AsyncSession = Depends(get_session),
) -> RetrainResponse:
    if not optimizer_config.enabled:
        return RetrainResponse(
            trained=False,
            version=0,
            samples_used=0,
            message="optimizer is disabled (OPTIMIZER_ENABLED=false)",
        )

    records = await repository.recent_trace_records(
        session, limit=_MAX_TRAINING_RECORDS
    )
    minimum = (
        optimizer_config.min_samples
        if payload.min_samples is None
        else max(1, payload.min_samples)
    )
    if len(records) < minimum:
        return RetrainResponse(
            trained=False,
            version=0,
            samples_used=len(records),
            message=(
                f"need at least {minimum} persisted traces to learn a policy; "
                f"found {len(records)}"
            ),
        )

    existing, _ = await repository.list_policy_states(
        session, limit=1, offset=0
    )
    next_version = (int(existing[0].version) + 1) if existing else 1
    snapshot = learn_policy(
        records,
        min_samples=minimum,
        version=next_version,
    )
    row = await repository.create_policy_state(
        session,
        version=snapshot.version,
        policy=snapshot.to_payload(),
        metrics=snapshot.metrics,
        active=payload.activate,
    )
    await session.commit()
    if payload.activate:
        snapshot = snapshot.model_copy(
            update={"active": True, "created_at": row.created_at}
        )
        set_active_policy_snapshot(snapshot)
    else:
        snapshot = snapshot.model_copy(
            update={"active": False, "created_at": row.created_at}
        )

    return RetrainResponse(
        trained=True,
        version=snapshot.version,
        samples_used=len(records),
        message=(
            "policy learned and activated"
            if payload.activate
            else "policy learned (not activated)"
        ),
        policy=snapshot.to_payload(),
        metrics=snapshot.metrics,
    )


@router.post(
    "/optimizer/rollback",
    response_model=PolicyResponse,
    summary="Activate a previous policy version",
)
async def rollback_policy(
    payload: RollbackRequest,
    session: AsyncSession = Depends(get_session),
) -> PolicyResponse:
    row = await repository.activate_policy_version(session, payload.version)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"policy version {payload.version} not found",
        )
    await session.commit()
    snapshot = policy_from_state_row(
        version=row.version,
        policy_json=row.policy_json,
        metrics_json=row.metrics_json,
        created_at=row.created_at,
        active=row.active,
    )
    set_active_policy_snapshot(snapshot)
    return _to_response(snapshot)


@router.get(
    "/optimizer/curve",
    response_model=OptimizerCurveResponse,
    summary="Read the latest optimizer learning curve",
)
async def get_optimizer_curve() -> OptimizerCurveResponse:
    candidates = sorted(
        _EVAL_RESULTS.glob("optimizer_curve_*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        return OptimizerCurveResponse(available=False, command=_CURVE_COMMAND)
    latest = candidates[0]
    try:
        payload = json.loads(latest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return OptimizerCurveResponse(available=False, command=_CURVE_COMMAND)
    return OptimizerCurveResponse(
        available=True,
        path=str(latest),
        command=_CURVE_COMMAND,
        rounds=list(payload.get("rounds") or []),
        before=dict(payload.get("before") or {}),
        after=dict(payload.get("after") or {}),
        generated_at=payload.get("generated_at"),
    )


__all__ = ["load_active_policy", "router"]
