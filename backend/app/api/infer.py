"""Inference, route-alias, and fixed-vs-adaptive comparison endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.errors import APIError
from app.core.limits import INFERENCE_RATE_LIMIT, inference_limiter
from app.api.serializers import (
    compare_to_response,
    record_to_inference_response,
)
from app.schemas.api import (
    CompareRequest,
    CompareResponse,
    InferenceRequest,
    InferenceResponse,
)
from app.services.inference import (
    InferenceExecutionError,
    compare_inference,
    run_inference,
)

router = APIRouter()


def _attachment_dict(attachment) -> dict[str, str] | None:
    if attachment is None:
        return None
    payload = {
        "mime_type": attachment.mime_type,
        "data_base64": attachment.data_base64,
    }
    if attachment.filename:
        payload["filename"] = attachment.filename
    return payload


async def _execute_infer(
    payload: InferenceRequest,
    session: AsyncSession,
) -> InferenceResponse:
    try:
        record = await run_inference(
            payload.prompt,
            budget=payload.budget,
            force_pathway=payload.force_pathway,
            session=session,
            image=_attachment_dict(payload.image),
            audio=_attachment_dict(payload.audio),
        )
    except InferenceExecutionError as exc:
        raise APIError(
            502,
            "model_unavailable",
            "Inference execution failed",
            details={"reason": str(exc)},
        ) from exc
    return record_to_inference_response(record)


@router.post(
    "/infer",
    response_model=InferenceResponse,
    summary="Run adaptive inference",
)
@inference_limiter.limit(INFERENCE_RATE_LIMIT)
async def infer(
    request: Request,
    response: Response,
    payload: InferenceRequest,
    session: AsyncSession = Depends(get_session),
) -> InferenceResponse:
    del request, response  # consumed by slowapi
    return await _execute_infer(payload, session)


@router.post(
    "/route",
    response_model=InferenceResponse,
    summary="Alias for /infer",
)
@inference_limiter.limit(INFERENCE_RATE_LIMIT)
async def route(
    request: Request,
    response: Response,
    payload: InferenceRequest,
    session: AsyncSession = Depends(get_session),
) -> InferenceResponse:
    del request, response  # consumed by slowapi
    return await _execute_infer(payload, session)


@router.post(
    "/compare",
    response_model=CompareResponse,
    summary="Compare adaptive inference with a fixed-large baseline",
)
@inference_limiter.limit(INFERENCE_RATE_LIMIT)
async def compare(
    request: Request,
    response: Response,
    payload: CompareRequest,
    session: AsyncSession = Depends(get_session),
) -> CompareResponse:
    del request, response  # consumed by slowapi
    try:
        record, fixed, savings = await compare_inference(
            payload.prompt,
            budget=payload.budget,
            force_pathway=payload.force_pathway,
            baseline_mode=payload.baseline_mode,
            session=session,
            image=_attachment_dict(payload.image),
            audio=_attachment_dict(payload.audio),
        )
    except InferenceExecutionError as exc:
        raise APIError(
            502,
            "model_unavailable",
            "Comparison execution failed",
            details={"reason": str(exc)},
        ) from exc
    return compare_to_response(record, fixed, savings)


__all__ = ["router"]
