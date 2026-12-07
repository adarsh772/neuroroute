"""Shared pytest configuration and fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.models import Base  # noqa: E402


@pytest.fixture(autouse=True)
def _hermetic_environment(monkeypatch):
    """Clear provider credentials and block real model calls for every test."""

    from app.config import PROVIDER_ENV_KEYS, settings
    from app.nodes import models

    for env_name in PROVIDER_ENV_KEYS.values():
        monkeypatch.delenv(env_name, raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr(settings, "tavily_api_key", "")
    monkeypatch.setattr(settings, "ollama_api_base", "")
    monkeypatch.setattr(settings, "seed_demo_data", False)

    def _blocked_litellm():
        raise RuntimeError("real litellm call blocked in the hermetic test suite")

    monkeypatch.setattr(models, "_get_litellm", _blocked_litellm)


@pytest.fixture(autouse=True)
def _offline_judge(monkeypatch):
    """Keep the unit suite hermetic even when a real provider key is present.

    Dedicated judge tests re-enable this and monkeypatch ``call_model``.
    """

    from app.config import benchmark as benchmark_config

    monkeypatch.setattr(benchmark_config, "judge_enabled", False)


@pytest.fixture(autouse=True)
def _reset_process_caches():
    """Keep cross-test process caches from leaking state between cases."""

    from app.core.metrics import clear_baseline_cache
    from app.core.optimizer import reset_optimizer_cache
    from app.core.semantic_cache import reset_semantic_cache
    from app.nodes.models import reset_provider_guards

    reset_semantic_cache()
    clear_baseline_cache()
    reset_optimizer_cache()
    reset_provider_guards()
    yield
    reset_semantic_cache()
    clear_baseline_cache()
    reset_optimizer_cache()
    reset_provider_guards()


@pytest_asyncio.fixture
async def db_session(tmp_path: Path):
    """Provide an isolated async SQLite session with the full schema."""

    db_path = tmp_path / "neuroroute-test.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_path.as_posix()}",
        future=True,
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with factory() as session:
        yield session
    await engine.dispose()
