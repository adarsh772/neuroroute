"""Extended tool tests: web search, sandboxed Python, and tool selection."""

from __future__ import annotations

import subprocess

import pytest

import app.nodes.tools as tools
from app.config import settings
from app.nodes.tools import (
    UnsafePythonError,
    execute_tool,
    extract_python_code,
    tool_node,
    validate_python,
)


def test_extract_python_code_from_fence() -> None:
    prompt = "Please run:\n```python\nprint(sum(range(5)))\n```\nThanks"
    assert extract_python_code(prompt) == "print(sum(range(5)))"
    assert extract_python_code("no code here") is None


@pytest.mark.parametrize(
    "code",
    [
        "import os",
        "from os import path",
        "open('/etc/passwd')",
        "__import__('os')",
        "x = object.__class__",
    ],
)
def test_validate_python_rejects_unsafe_code(code: str) -> None:
    with pytest.raises(UnsafePythonError):
        validate_python(code)


def test_validate_python_accepts_safe_code() -> None:
    tree = validate_python("print(sum(range(5)))")
    assert tree is not None


@pytest.mark.asyncio
async def test_python_tool_runs_sandboxed(monkeypatch) -> None:
    def fake_run(code: str, timeout_s: float):
        assert code == "print(sum(range(5)))"
        return subprocess.CompletedProcess([], 0, stdout="10\n", stderr="")

    monkeypatch.setattr(tools, "_run_python_subprocess", fake_run)
    result = await execute_tool("python", "print(sum(range(5)))")
    assert result.ok is True
    assert result.output == "10"
    assert result.value is None


@pytest.mark.asyncio
async def test_python_tool_surfaces_runtime_error(monkeypatch) -> None:
    def fake_run(code: str, timeout_s: float):
        return subprocess.CompletedProcess([], 1, stdout="", stderr="boom")

    monkeypatch.setattr(tools, "_run_python_subprocess", fake_run)
    result = await execute_tool("python", "print(1)")
    assert result.ok is False
    assert "boom" in (result.error or "")


@pytest.mark.asyncio
async def test_unknown_tool_is_reported() -> None:
    result = await execute_tool("does-not-exist", "x")
    assert result.ok is False
    assert "unknown tool" in (result.error or "")


@pytest.mark.asyncio
async def test_search_tool_formats_results(monkeypatch) -> None:
    async def fake_search(query: str, timeout_s: float):
        return [
            {"title": "Example", "url": "https://example.com", "snippet": "A snippet"}
        ]

    monkeypatch.setattr(settings, "tavily_api_key", "")
    monkeypatch.setattr(tools, "_duckduckgo_search", fake_search)
    result = await execute_tool("search", "python asyncio")
    assert result.ok is True
    assert "untrusted data" in (result.output or "")
    assert "Example" in (result.output or "")


@pytest.mark.asyncio
async def test_search_tool_degrades_when_providers_fail(monkeypatch) -> None:
    async def broken_search(query: str, timeout_s: float):
        raise RuntimeError("network down")

    monkeypatch.setattr(settings, "tavily_api_key", "")
    monkeypatch.setattr(tools, "_duckduckgo_search", broken_search)
    result = await execute_tool("search", "anything")
    assert result.ok is False
    assert "unavailable" in (result.error or "")


@pytest.mark.asyncio
async def test_tool_node_treats_explicit_input_as_calculator() -> None:
    updates = await tool_node(
        {
            "prompt": "do the math",
            "needs_tool": True,
            "tool_input": "17 * (3 + 4)",
        }
    )
    assert updates["used_tools"] is True
    assert updates["tool_name"] == "calculator"
    assert "119" in (updates["tool_result"] or "")


@pytest.mark.asyncio
async def test_tool_node_selects_python_from_prompt(monkeypatch) -> None:
    def fake_run(code: str, timeout_s: float):
        return subprocess.CompletedProcess([], 0, stdout="ok\n", stderr="")

    monkeypatch.setattr(tools, "_run_python_subprocess", fake_run)
    updates = await tool_node(
        {
            "prompt": "Run this:\n```python\nprint('ok')\n```",
            "needs_tool": True,
        }
    )
    assert updates["tool_name"] == "python"
    assert updates["used_tools"] is True
    assert "ok" in (updates["tool_result"] or "")


@pytest.mark.asyncio
async def test_tool_node_skips_without_tool() -> None:
    updates = await tool_node({"prompt": "just chat", "needs_tool": False})
    assert updates["used_tools"] is False
    assert updates["tool_name"] is None
    assert updates["node_timings"][0].status == "skipped"


@pytest.mark.asyncio
async def test_tool_node_ignores_unknown_tool_name_but_uses_math_input() -> None:
    updates = await tool_node(
        {"prompt": "x", "needs_tool": True, "tool_name": "nope", "tool_input": "1"}
    )
    # An unknown explicit tool name is not in the registry; the numeric input is
    # still safely routed to the calculator rather than dropped.
    assert updates["used_tools"] is True
    assert updates["tool_name"] == "calculator"
    assert "1 = 1" in (updates["tool_result"] or "")
