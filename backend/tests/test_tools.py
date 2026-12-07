"""Tests for the sandboxed calculator and tool node."""

from __future__ import annotations

import math

import pytest

from app.nodes.tools import (
    SafeMathError,
    ToolResult,
    execute_tool,
    extract_expression,
    safe_eval,
    tool_node,
)


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("1 + 2 * 3", 7),
        ("(1 + 2) * 3", 9),
        ("2 ** 10", 1024),
        ("2 ^ 5", 32),
        ("17 % 5", 2),
        ("17 // 5", 3),
        ("sqrt(144)", 12),
        ("round(3.14159, 2)", 3.14),
        ("abs(-9)", 9),
        ("min(4, 2, 8)", 2),
        ("max(4, 2, 8)", 8),
        ("sum(1, 2, 3, 4)", 10),
        ("factorial(5)", 120),
        ("log(e)", 1),
        ("log10(1000)", 3),
        ("floor(2.9)", 2),
        ("ceil(2.1)", 3),
        ("sin(0)", 0),
        ("cos(0)", 1),
        ("tan(0)", 0),
        ("pi", math.pi),
    ],
)
def test_safe_eval_supports_whitelisted_math(expression: str, expected: float) -> None:
    assert safe_eval(expression) == pytest.approx(expected)


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "   ",
        "1 / 0",
        "1 // 0",
        "1 % 0",
        "2 ** 10000",
        "factorial(1000)",
        "factorial(-1)",
        "factorial(2.5)",
        "sqrt(-1)",
        "log(0)",
        "1e309",
        "__import__('os')",
        "open('/etc/passwd')",
        "(1).__class__",
        "().__class__.__bases__",
        "lambda: 1",
        "[x for x in range(3)]",
        "(1, 2)",
        "'hello'",
        "True",
        "None",
        "a + 1",
        "1; 2",
        "1 and 2",
        "1 if 2 else 3",
        "pow(2, 10000)",
        "round(1.2, 1.3)",
        "+".join(["1"] * 600),
    ],
)
def test_safe_eval_rejects_unsafe_or_invalid_input(expression: str) -> None:
    with pytest.raises(SafeMathError):
        safe_eval(expression)


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        ("Calculate 17 * (3 + 4)", "17 * (3 + 4)"),
        ("What is `sqrt(144)`?", "sqrt(144)"),
        ("Please compute 2 ** 10 for me", "2 ** 10"),
        ("No math here at all", None),
        ("What is 42?", None),
    ],
)
def test_extract_expression(prompt: str, expected: str | None) -> None:
    assert extract_expression(prompt) == expected


async def test_execute_tool_success() -> None:
    result = await execute_tool("calculator", "12 * 3")
    assert isinstance(result, ToolResult)
    assert result.ok is True
    assert result.output == "36"
    assert result.value == 36
    assert result.error is None
    assert result.latency_ms >= 0


async def test_execute_tool_unknown_and_error() -> None:
    unknown = await execute_tool("definitely-not-a-tool", "hello")
    assert unknown.ok is False
    assert "unknown tool" in (unknown.error or "")

    invalid = await execute_tool("calculator", "1 / 0")
    assert invalid.ok is False
    assert "division by zero" in (invalid.error or "")


async def test_tool_node_executes_and_records_timing() -> None:
    state = {
        "prompt": "Calculate 12 * (3 + 4)",
        "needs_tool": True,
    }
    updates = await tool_node(state)

    assert updates["tool_name"] == "calculator"
    assert updates["tool_result"] == "12 * (3 + 4) = 84"
    assert updates["used_tools"] is True
    assert len(updates["node_timings"]) == 1
    timing = updates["node_timings"][0]
    assert timing.node == "tool"
    assert timing.status == "ok"
    assert timing.duration_ms >= 0
    assert updates["tool_results"][0]["ok"] is True


async def test_tool_node_uses_explicit_input() -> None:
    state = {
        "prompt": "Do the calculation",
        "needs_tool": True,
        "tool_input": "9 * 9",
    }
    updates = await tool_node(state)
    assert updates["tool_result"] == "9 * 9 = 81"


async def test_tool_node_skips_when_no_expression_or_not_needed() -> None:
    updates = await tool_node({"prompt": "Tell me a joke", "needs_tool": True})
    assert updates["used_tools"] is False
    assert updates["node_timings"][0].status == "skipped"

    updates = await tool_node({"prompt": "Calculate 2 + 2", "needs_tool": False})
    assert updates["used_tools"] is False
    assert updates["node_timings"][0].status == "skipped"


async def test_tool_node_records_error_without_raising() -> None:
    state = {
        "prompt": "Calculate 1 / 0",
        "needs_tool": True,
    }
    updates = await tool_node(state)
    assert updates["used_tools"] is True
    assert updates["tool_result"].startswith("Tool error:")
    assert updates["node_timings"][0].status == "error"
    assert updates["node_timings"][0].error
