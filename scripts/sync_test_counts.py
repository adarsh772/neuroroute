#!/usr/bin/env python
"""Run the real test suites and sync their counts into the docs.

Usage:
    python scripts/sync_test_counts.py

The script never guesses a count. It runs ``pytest -q`` in ``backend/`` and
``npm.cmd run test:run`` in ``frontend/`` and copies the parsed totals into the
marked blocks in README.md, docs/SETUP.md, docs/TESTING.md, and docs/RESULTS.md.
"""

from __future__ import annotations

import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
START = "<!-- TESTS:START -->"
END = "<!-- TESTS:END -->"
FILES = [
    REPO_ROOT / "README.md",
    REPO_ROOT / "docs" / "SETUP.md",
    REPO_ROOT / "docs" / "TESTING.md",
    REPO_ROOT / "docs" / "RESULTS.md",
]


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        env={**subprocess.os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def _backend_counts() -> tuple[int, int]:
    result = _run([sys.executable, "-m", "pytest", "-q"], REPO_ROOT / "backend")
    output = f"{result.stdout}\n{result.stderr}"
    # Strip ANSI escape sequences
    ansi_escape = re.compile(r"\x1b\[[0-9;]*m")
    clean = ansi_escape.sub("", output)
    passed = re.search(r"(\d+) passed", clean)
    skipped = re.search(r"(\d+) skipped", clean)
    if not passed:
        raise SystemExit("Could not parse backend pytest counts.")
    return int(passed.group(1)), int(skipped.group(1)) if skipped else 0


def _frontend_counts() -> tuple[int, str]:
    result = _run(["npm.cmd", "run", "test:run"], REPO_ROOT / "frontend")
    output = f"{result.stdout}\n{result.stderr}"
    # Strip ANSI escape sequences
    ansi_escape = re.compile(r"\x1b\[[0-9;]*m")
    clean = ansi_escape.sub("", output)
    match = re.search(r"Tests\s+(\d+) passed", clean)
    if not match:
        raise SystemExit("Could not parse frontend vitest counts.")
    status = "passed" if result.returncode == 0 else "FAILED"
    return int(match.group(1)), status


def _replace_block(path: Path, block: str) -> None:
    text = path.read_text(encoding="utf-8")
    if START in text and END in text:
        before, rest = text.split(START, 1)
        _, after = rest.split(END, 1)
        path.write_text(f"{before}{block}{after}", encoding="utf-8")
        return
    path.write_text(f"{text.rstrip()}\n\n{block}\n", encoding="utf-8")


def main() -> int:
    backend_passed, backend_skipped = _backend_counts()
    frontend_passed, frontend_status = _frontend_counts()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    block = (
        f"{START}\n"
        f"Backend: **{backend_passed} passed**, {backend_skipped} skipped · "
        f"Frontend: **{frontend_passed} passed** ({frontend_status}) · "
        f"synced {stamp}\n"
        f"{END}"
    )
    for path in FILES:
        _replace_block(path, block)
    changelog = REPO_ROOT / "CHANGELOG.md"
    with changelog.open("a", encoding="utf-8") as handle:
        handle.write(
            f"\n- Verification ({stamp}): backend {backend_passed} passed "
            f"({backend_skipped} skipped), frontend {frontend_passed} passed.\n"
        )
    print(
        f"Synced backend={backend_passed} passed/{backend_skipped} skipped, "
        f"frontend={frontend_passed} passed."
    )
    return 0 if frontend_status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
