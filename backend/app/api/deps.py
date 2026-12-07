"""Shared FastAPI dependencies."""

from __future__ import annotations

from typing import Any

from fastapi import Request

from app.db.session import get_session
from app.graph.workflow import get_graph


def get_compiled_graph(request: Request) -> Any:
    """Return the graph compiled during lifespan, with a lazy fallback."""

    graph = getattr(request.app.state, "graph", None)
    return graph if graph is not None else get_graph()


__all__ = ["get_compiled_graph", "get_session"]
