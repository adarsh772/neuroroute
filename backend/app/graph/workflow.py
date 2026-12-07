"""Compiled LangGraph workflow for dynamic NeuroRoute pathways.

The graph is compiled once and reused.  Routing is data-driven: the planner
selects the initial tier and augmentation nodes, while the escalation gate can
move the request one tier upward after each confidence check.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.config import routing
from app.core.estimator import estimator_node
from app.graph.confidence import confidence_node
from app.graph.nodes import (
    escalation_gate_node,
    finalize_node,
    make_traced_node,
    planner_node,
)
from app.graph.state import GraphState, initial_state, llm_node_for_tier
from app.nodes.audio import audio_node
from app.nodes.models import large_llm_node, medium_llm_node, small_llm_node
from app.nodes.retriever import retriever_node
from app.nodes.tools import tool_node
from app.nodes.verifier import verifier_node
from app.nodes.vision import vision_node
from app.schemas.trace import Budget


def route_after_planner(state: GraphState) -> str:
    """Choose the first execution node after planning."""

    if state.get("next_action") == "finalize":
        return "finalize"
    planned = state.get("planned_pathway") or []
    if "vision" in planned:
        return "vision"
    if "audio" in planned:
        return "audio"
    if state.get("needs_rag"):
        return "retriever"
    if state.get("needs_tool"):
        return "tool"
    return llm_node_for_tier(state.get("target_tier"))


def route_after_vision(state: GraphState) -> str:
    """Continue after the vision node."""

    planned = state.get("planned_pathway") or []
    if "audio" in planned and not state.get("used_audio"):
        return "audio"
    if state.get("needs_rag"):
        return "retriever"
    if state.get("needs_tool"):
        return "tool"
    return llm_node_for_tier(state.get("target_tier"))


def route_after_audio(state: GraphState) -> str:
    """Continue after the audio node."""

    if state.get("needs_rag"):
        return "retriever"
    if state.get("needs_tool"):
        return "tool"
    return llm_node_for_tier(state.get("target_tier"))


def route_after_augmentation(state: GraphState) -> str:
    """Continue from retrieval/tool execution to the next needed node."""

    if state.get("needs_tool"):
        return "tool"
    return llm_node_for_tier(state.get("target_tier"))


def route_after_llm(state: GraphState) -> str:
    """Run the verifier when required, otherwise go straight to confidence."""

    if state.get("needs_verifier"):
        return "verifier"
    return "confidence"


def route_after_gate(state: GraphState) -> str:
    """Follow the escalation gate's explicit next action."""

    action = state.get("next_action")
    if action in ("medium_llm", "large_llm"):
        return action
    return "finalize"


def build_graph() -> Any:
    """Build and compile the Phase 3 state graph.

    The returned object is a compiled LangGraph runnable.  No checkpointer is
    attached in Phase 3; persistence belongs to the API layer in Phase 4.
    """

    graph = StateGraph(GraphState)

    graph.add_node(
        "estimator", make_traced_node("estimator", estimator_node)
    )
    graph.add_node("planner", planner_node)
    graph.add_node("vision", make_traced_node("vision", vision_node))
    graph.add_node("audio", make_traced_node("audio", audio_node))
    graph.add_node(
        "retriever", make_traced_node("retriever", retriever_node)
    )
    graph.add_node("tool", make_traced_node("tool", tool_node))
    graph.add_node(
        "small_llm", make_traced_node("small_llm", small_llm_node)
    )
    graph.add_node(
        "medium_llm", make_traced_node("medium_llm", medium_llm_node)
    )
    graph.add_node(
        "large_llm", make_traced_node("large_llm", large_llm_node)
    )
    graph.add_node(
        "verifier", make_traced_node("verifier", verifier_node)
    )
    graph.add_node(
        "confidence", make_traced_node("confidence", confidence_node)
    )
    graph.add_node("escalation_gate", escalation_gate_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "estimator")
    graph.add_edge("estimator", "planner")

    graph.add_conditional_edges(
        "planner",
        route_after_planner,
        {
            "vision": "vision",
            "audio": "audio",
            "retriever": "retriever",
            "tool": "tool",
            "small_llm": "small_llm",
            "medium_llm": "medium_llm",
            "large_llm": "large_llm",
            "finalize": "finalize",
        },
    )

    graph.add_conditional_edges(
        "vision",
        route_after_vision,
        {
            "audio": "audio",
            "retriever": "retriever",
            "tool": "tool",
            "small_llm": "small_llm",
            "medium_llm": "medium_llm",
            "large_llm": "large_llm",
        },
    )
    graph.add_conditional_edges(
        "audio",
        route_after_audio,
        {
            "retriever": "retriever",
            "tool": "tool",
            "small_llm": "small_llm",
            "medium_llm": "medium_llm",
            "large_llm": "large_llm",
        },
    )

    graph.add_conditional_edges(
        "retriever",
        route_after_augmentation,
        {
            "tool": "tool",
            "small_llm": "small_llm",
            "medium_llm": "medium_llm",
            "large_llm": "large_llm",
        },
    )
    graph.add_conditional_edges(
        "tool",
        lambda state: llm_node_for_tier(state.get("target_tier")),
        {
            "small_llm": "small_llm",
            "medium_llm": "medium_llm",
            "large_llm": "large_llm",
        },
    )

    for node_name in ("small_llm", "medium_llm", "large_llm"):
        graph.add_conditional_edges(
            node_name,
            route_after_llm,
            {
                "verifier": "verifier",
                "confidence": "confidence",
            },
        )

    graph.add_edge("verifier", "confidence")
    graph.add_edge("confidence", "escalation_gate")
    graph.add_conditional_edges(
        "escalation_gate",
        route_after_gate,
        {
            "medium_llm": "medium_llm",
            "large_llm": "large_llm",
            "finalize": "finalize",
        },
    )
    graph.add_edge("finalize", END)

    return graph.compile()


@lru_cache(maxsize=1)
def get_graph() -> Any:
    """Return the process-wide compiled graph."""

    return build_graph()


async def run_workflow(
    prompt: str,
    *,
    budget: Budget | dict[str, Any] | None = None,
    force_pathway: list[str] | None = None,
    request_id: str | None = None,
    image: dict[str, Any] | None = None,
    audio: dict[str, Any] | None = None,
) -> GraphState:
    """Run one prompt through the compiled workflow."""

    state = initial_state(
        prompt,
        budget=budget,
        force_pathway=force_pathway,
        request_id=request_id,
        image=image,
        audio=audio,
    )
    result = await get_graph().ainvoke(
        state,
        config={"recursion_limit": routing.graph_recursion_limit},
    )
    return result  # type: ignore[return-value]


# Friendly aliases for callers that describe the operation as a graph run or
# compilation step.
run_graph = run_workflow
compile_graph = build_graph


__all__ = [
    "build_graph",
    "compile_graph",
    "get_graph",
    "route_after_augmentation",
    "route_after_gate",
    "route_after_llm",
    "route_after_audio",
    "route_after_planner",
    "route_after_vision",
    "run_graph",
    "run_workflow",
]
