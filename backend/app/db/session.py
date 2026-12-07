"""Async SQLAlchemy engine and session helpers.

Production uses PostgreSQL (Neon, Supabase, RDS, ...) through ``DATABASE_URL``.
SQLite remains the zero-friction local/test fallback when no URL is supplied.
Neon-style ``sslmode=require`` URLs are normalised for ``asyncpg`` so the same
connection string works whether it came from the Neon dashboard or from a
local ``.env`` file.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings
from app.db.models import Base

_DEFAULT_SQLITE_URL = "sqlite+aiosqlite:///./neuroroute.db"


def normalize_database_url(url: str) -> tuple[str, dict[str, Any]]:
    """Return an async SQLAlchemy URL plus driver ``connect_args``.

    Handles the aliases used by hosted Postgres providers:

    * ``postgres://`` and ``postgresql://`` -> ``postgresql+asyncpg://``
    * ``sslmode=require`` / ``channel_binding`` -> asyncpg ``ssl=True``
    * Neon hosts default to TLS even when the URL omits ``sslmode``
    """

    raw = (url or "").strip() or _DEFAULT_SQLITE_URL
    if raw.startswith("postgres://"):
        raw = "postgresql+asyncpg://" + raw[len("postgres://") :]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+asyncpg://" + raw[len("postgresql://") :]
    elif raw.startswith("postgresql+psycopg2://"):
        raw = "postgresql+asyncpg://" + raw[len("postgresql+psycopg2://") :]
    elif raw.startswith("postgresql+psycopg://"):
        raw = "postgresql+asyncpg://" + raw[len("postgresql+psycopg://") :]

    if not raw.startswith("postgresql+asyncpg://"):
        return raw, {}

    parts = urlsplit(raw)
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    lowered = {key.lower(): value for key, value in query_pairs}
    sslmode = str(lowered.get("sslmode", "")).lower()
    host = (parts.hostname or "").lower()
    require_ssl = sslmode in {"require", "verify-ca", "verify-full"} or (
        host.endswith(".neon.tech") or host.endswith(".supabase.co")
    )
    if sslmode == "disable":
        require_ssl = False

    # asyncpg does not understand libpq's ``sslmode`` or ``channel_binding``
    # query parameters; passing them through would make the connect fail.
    kept = [
        (key, value)
        for key, value in query_pairs
        if key.lower() not in {"sslmode", "channel_binding", "ssl"}
    ]
    normalized = urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(kept),
            parts.fragment,
        )
    )
    connect_args: dict[str, Any] = {}
    if require_ssl:
        connect_args["ssl"] = True
    return normalized, connect_args


DATABASE_URL, CONNECT_ARGS = normalize_database_url(settings.database_url)

_engine_kwargs: dict[str, Any] = {"echo": False, "future": True}
if DATABASE_URL.startswith("postgresql+asyncpg://"):
    _engine_kwargs.update(
        {
            "pool_pre_ping": True,
            "pool_size": 5,
            "max_overflow": 10,
            "pool_recycle": 1800,
            "connect_args": CONNECT_ARGS,
        }
    )

engine: AsyncEngine = create_async_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


_ADDITIVE_TRACE_COLUMNS: dict[str, str] = {
    "request_id": "VARCHAR(64)",
    "escalation_count": "INTEGER",
    "escalation_history": "JSON",
    "confidence_passed": "BOOLEAN",
    "confidence_breakdown": "JSON",
    "verification": "JSON",
    "degraded": "BOOLEAN",
    "degradation_reasons": "JSON",
    "response_tier": "VARCHAR(20)",
    "baseline_source": "VARCHAR(20)",
    "node_timings": "JSON",
    "stop_reason": "VARCHAR(40)",
    "cache_hit": "BOOLEAN",
    "citations": "JSON",
    "router_source": "VARCHAR(20)",
    "observed_tier": "VARCHAR(20)",
    "response_provider": "VARCHAR(40)",
    "response_model": "VARCHAR(160)",
    "plan_source": "VARCHAR(20)",
    "self_consistency": "JSON",
    "speculative_extra_cost_usd": "FLOAT",
    "used_vision": "BOOLEAN",
    "used_audio": "BOOLEAN",
}

_ADDITIVE_BENCHMARK_COLUMNS: dict[str, str] = {
    "adaptive_accuracy_pct": "FLOAT",
    "fixed_large_accuracy_pct": "FLOAT",
    "fixed_small_accuracy_pct": "FLOAT",
    "measured": "BOOLEAN",
}

_ADDITIVE_TRACE_INDEXES: dict[str, str] = {
    "ix_inference_traces_request_id": (
        "CREATE INDEX IF NOT EXISTS ix_inference_traces_request_id "
        "ON inference_traces (request_id)"
    ),
    "ix_inference_traces_confidence_passed": (
        "CREATE INDEX IF NOT EXISTS ix_inference_traces_confidence_passed "
        "ON inference_traces (confidence_passed)"
    ),
    "ix_inference_traces_degraded": (
        "CREATE INDEX IF NOT EXISTS ix_inference_traces_degraded "
        "ON inference_traces (degraded)"
    ),
}


def _ensure_additive_columns(connection: Connection) -> None:
    """Add Phase 4 trace columns to an existing development database.

    ``Base.metadata.create_all`` creates new tables but never alters existing
    ones.  These additions are intentionally nullable/idempotent so a local
    SQLite database from Phases 1-3 can be upgraded without losing traces.
    The same statements are valid on PostgreSQL.
    """

    inspector = inspect(connection)
    if "inference_traces" not in inspector.get_table_names():
        return

    existing = {
        column["name"]
        for column in inspector.get_columns("inference_traces")
    }
    for name, ddl in _ADDITIVE_TRACE_COLUMNS.items():
        if name not in existing:
            connection.execute(
                text(
                    f"ALTER TABLE inference_traces ADD COLUMN {name} {ddl}"
                )
            )
    existing_indexes = {
        index["name"]
        for index in inspector.get_indexes("inference_traces")
    }
    for name, statement in _ADDITIVE_TRACE_INDEXES.items():
        if name not in existing_indexes:
            connection.execute(text(statement))

    # Additive benchmark columns (Phase 2 accuracy / measured flag).
    if "benchmark_runs" in inspector.get_table_names():
        benchmark_columns = {
            column["name"]
            for column in inspector.get_columns("benchmark_runs")
        }
        for name, ddl in _ADDITIVE_BENCHMARK_COLUMNS.items():
            if name not in benchmark_columns:
                connection.execute(
                    text(
                        f"ALTER TABLE benchmark_runs ADD COLUMN {name} {ddl}"
                    )
                )


async def init_db() -> None:
    """Create tables and apply additive schema upgrades."""

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_ensure_additive_columns)


async def dispose_db() -> None:
    """Dispose the global engine (used by tests/shutdown)."""

    await engine.dispose()


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Provide a transactional session scope."""

    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session."""

    async with SessionLocal() as session:
        yield session


async def ping_database() -> bool:
    """Return True when the configured database answers a trivial query."""

    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


__all__ = [
    "CONNECT_ARGS",
    "DATABASE_URL",
    "SessionLocal",
    "dispose_db",
    "engine",
    "get_session",
    "init_db",
    "normalize_database_url",
    "ping_database",
    "session_scope",
]
