"""NeuroRoute FastAPI application entrypoint."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.benchmark import benchmark_run, latest_results
from app.api.errors import register_exception_handlers
from app.api.health import (
    api_health_check,
    build_health_response,
    check_ollama,
)
from app.api.infer import compare, infer
from app.api.infer import route as route_alias
from app.api.metrics import (
    get_calibration,
    get_metrics,
    get_trace,
    list_traces,
)
from app.api.middleware import (
    BodySizeLimitMiddleware,
    RateLimitMiddleware,
    RequestIDMiddleware,
)
from app.api.optimizer import (
    get_optimizer_curve,
    get_policy,
    load_active_policy,
    retrain_policy,
    rollback_policy,
)
from app.api.rate_limit import InMemoryRateLimiter
from app.config import api as api_config
from app.config import provider_availability, settings
from app.core.limits import inference_limiter
from app.db.seed import maybe_seed_demo_traces
from app.db.session import dispose_db, init_db, session_scope
from app.graph.workflow import get_graph
from app.nodes.models import warm_model_gateway, warm_model_routes
from app.schemas.api import (
    BenchmarkRunResponse,
    CalibrationResponse,
    CompareResponse,
    HealthResponse,
    InferenceResponse,
    MetricsResponse,
    OptimizerCurveResponse,
    PolicyResponse,
    RetrainResponse,
    TraceDetail,
    TraceListResponse,
)


@asynccontextmanager
async def lifespan(application: FastAPI) -> Any:
    """Initialize persistence and compile the graph once per process."""

    await init_db()
    # Populate the public dashboard on first boot.  This is a no-op once any
    # real (or previously seeded) trace exists.
    try:
        seeded = await maybe_seed_demo_traces()
        if seeded:
            logging.getLogger("neuroroute.startup").info(
                "seeded %s demo telemetry rows", seeded
            )
    except Exception:  # seeding must never block startup
        logging.getLogger("neuroroute.startup").warning(
            "demo telemetry seed skipped", exc_info=True
        )
    availability = provider_availability()
    key_state = " ".join(
        f"{name}={'yes' if bool(availability.get(name)) else 'no'}"
        for name in ("groq", "gemini", "openrouter")
    )
    tavily_state = "yes" if (settings.tavily_api_key or "").strip() else "no"
    logging.getLogger("neuroroute.startup").info(
        "provider keys present: %s tavily=%s", key_state, tavily_state
    )
    # Restore the active self-optimization policy so routing survives restarts.
    try:
        async with session_scope() as policy_session:
            await load_active_policy(policy_session)
    except Exception:  # policy loading must never block startup
        pass
    application.state.graph = get_graph()
    # The LiteLLM import is expensive; keep it out of the first request path.
    try:
        warm_model_gateway()
        await warm_model_routes()
    except Exception:  # provider warmup must never block startup
        pass
    application.state.started_at = time.monotonic()
    application.state.rate_limiter.reset()
    try:
        yield
    finally:
        await dispose_db()


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.app_title,
        version=settings.app_version,
        description=(
            "Self-optimizing AI inference routing and execution architecture. "
            "Dynamic DAG-based pathway construction with confidence gating and "
            "auto-escalation within budget limits."
        ),
        lifespan=lifespan,
    )

    limiter = InMemoryRateLimiter(
        enabled=api_config.rate_limit_enabled,
        limit=api_config.rate_limit_requests,
        window_s=api_config.rate_limit_window_s,
    )
    application.state.rate_limiter = limiter
    # slowapi reads the limiter from app.state.limiter.
    application.state.limiter = inference_limiter
    application.state.inference_limiter = inference_limiter
    application.state.started_at = time.monotonic()

    # Added first => innermost; CORS is added last so it wraps errors too.
    application.add_middleware(RateLimitMiddleware, limiter=limiter)
    application.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=api_config.max_request_bytes,
    )
    application.add_middleware(
        RequestIDMiddleware,
        header_name=api_config.request_id_header,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)

    # Register routes directly so ``app.routes`` exposes stable path objects
    # (FastAPI 0.142's include_router is lazy and stores proxy objects).
    application.add_api_route(
        "/api/v1/infer",
        infer,
        methods=["POST"],
        response_model=InferenceResponse,
        tags=["inference"],
        summary="Run adaptive inference",
    )
    application.add_api_route(
        "/api/v1/route",
        route_alias,
        methods=["POST"],
        response_model=InferenceResponse,
        tags=["inference"],
        summary="Alias for /api/v1/infer",
    )
    application.add_api_route(
        "/api/v1/compare",
        compare,
        methods=["POST"],
        response_model=CompareResponse,
        tags=["inference"],
        summary="Compare adaptive inference with a fixed-large baseline",
    )
    application.add_api_route(
        "/api/v1/metrics",
        get_metrics,
        methods=["GET"],
        response_model=MetricsResponse,
        tags=["metrics"],
        summary="Aggregate adaptive-vs-fixed KPI metrics",
    )
    application.add_api_route(
        "/api/v1/traces",
        list_traces,
        methods=["GET"],
        response_model=TraceListResponse,
        tags=["metrics"],
        summary="List persisted inference traces",
    )
    application.add_api_route(
        "/api/v1/traces/{trace_id}",
        get_trace,
        methods=["GET"],
        response_model=TraceDetail,
        tags=["metrics"],
        summary="Get one complete inference trace",
    )
    application.add_api_route(
        "/api/v1/benchmark/run",
        benchmark_run,
        methods=["POST"],
        response_model=BenchmarkRunResponse,
        tags=["benchmark"],
        summary="Run the 15-prompt fixed-vs-adaptive benchmark",
    )
    application.add_api_route(
        "/api/v1/benchmark/latest-results",
        latest_results,
        methods=["GET"],
        tags=["benchmark"],
        summary="Read the latest measured benchmark JSON",
    )
    application.add_api_route(
        "/api/v1/calibration",
        get_calibration,
        methods=["GET"],
        response_model=CalibrationResponse,
        tags=["metrics"],
        summary="Confidence calibration curve and expected calibration error",
    )
    application.add_api_route(
        "/api/v1/optimizer/policy",
        get_policy,
        methods=["GET"],
        response_model=PolicyResponse,
        tags=["optimizer"],
        summary="Get the active self-optimization policy",
    )
    application.add_api_route(
        "/api/v1/optimizer/retrain",
        retrain_policy,
        methods=["POST"],
        response_model=RetrainResponse,
        tags=["optimizer"],
        summary="Learn a new policy from persisted traces",
    )
    application.add_api_route(
        "/api/v1/optimizer/rollback",
        rollback_policy,
        methods=["POST"],
        response_model=PolicyResponse,
        tags=["optimizer"],
        summary="Activate a previous policy version",
    )
    application.add_api_route(
        "/api/v1/optimizer/curve",
        get_optimizer_curve,
        methods=["GET"],
        response_model=OptimizerCurveResponse,
        tags=["optimizer"],
        summary="Read the latest optimizer learning curve",
    )
    application.add_api_route(
        "/api/v1/health",
        api_health_check,
        methods=["GET"],
        response_model=HealthResponse,
        tags=["monitoring"],
        summary="Versioned health check",
    )

    @application.get(
        "/health",
        tags=["monitoring"],
        summary="Health check",
        response_model=HealthResponse,
    )
    async def health_check(request: Request) -> HealthResponse:
        return await build_health_response(request)

    @application.get("/", tags=["root"], summary="Root endpoint")
    async def root() -> dict[str, str]:
        return {
            "message": f"{settings.app_title} v{settings.app_version}",
            "health": "/health",
            "api": "/api/v1",
        }

    return application


app = create_app()


__all__ = [
    "app",
    "check_ollama",
    "create_app",
]
