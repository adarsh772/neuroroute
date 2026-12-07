"""Benchmark suite endpoint."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.errors import APIError
from app.benchmark.runner import run_benchmark
from app.schemas.api import BenchmarkRunRequest, BenchmarkRunResponse
from app.services.inference import InferenceExecutionError

router = APIRouter()


@router.post(
    "/benchmark/run",
    response_model=BenchmarkRunResponse,
    summary="Run the 53-prompt fixed-vs-adaptive benchmark",
)
async def benchmark_run(
    payload: BenchmarkRunRequest,
    session: AsyncSession = Depends(get_session),
) -> BenchmarkRunResponse:
    try:
        return await run_benchmark(
            run_name=payload.run_name,
            baseline_mode=payload.baseline_mode,
            prompt_ids=payload.prompt_ids,
            persist_traces=payload.persist_traces,
            include_ablations=payload.include_ablations,
            include_adversarial=payload.include_adversarial,
            session=session,
        )
    except ValueError as exc:
        raise APIError(
            422,
            "validation_error",
            str(exc),
        ) from exc
    except InferenceExecutionError as exc:
        raise APIError(
            502,
            "model_unavailable",
            "Benchmark execution failed",
            details={"reason": str(exc)},
        ) from exc


@router.get(
    "/benchmark/latest-results",
    summary="Read the latest measured benchmark JSON for Pareto charts",
)
async def latest_results() -> dict:
    results_dir = Path(__file__).resolve().parents[2] / "eval_results"
    candidates = sorted(
        results_dir.glob("results-*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        return {"available": False, "path": None, "benchmark": None}
    latest = candidates[0]
    try:
        payload = json.loads(latest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"available": False, "path": str(latest), "benchmark": None}
    return {
        "available": True,
        "path": str(latest),
        "environment": payload.get("environment", {}),
        "benchmark": payload.get("benchmark", {}),
    }


__all__ = ["router"]
