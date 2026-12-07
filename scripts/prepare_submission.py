#!/usr/bin/env python
"""Prepare a clean, secret-free NeuroRoute submission archive.

Usage
-----
    python scripts/prepare_submission.py --check   # scan only, no archive
    python scripts/prepare_submission.py           # build ../neuroroute_submission.zip

The packager never reads or prints the contents of ``.env``.  It excludes local
secrets and generated artefacts from the staging copy, then scans every text
file that *would* be shipped for common provider key prefixes.  A real key in a
shipped file is a hard failure.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_PATH = REPO_ROOT.parent / "neuroroute_submission.zip"

EXCLUDED_DIR_NAMES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "coverage",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".db", ".db-journal", ".sqlite", ".sqlite3", ".tmp"}
EXCLUDED_NAMES = {".env", ".env.local", ".DS_Store", "Thumbs.db"}

# Only long, high-entropy-looking prefixes are treated as real credentials.
# Short placeholders such as ``gsk_...`` in .env.example stay harmless.
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("groq", re.compile(r"gsk_[A-Za-z0-9]{20,}")),
    ("google", re.compile(r"AIza[0-9A-Za-z_-]{20,}")),
    ("google-oauth", re.compile(r"AQ\.[A-Za-z0-9_-]{20,}")),
    ("openrouter", re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}")),
    ("tavily", re.compile(r"tvly-[A-Za-z0-9]{20,}")),
    ("generic", re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9]{24,}")),
)

TEXT_SUFFIXES = {
    ".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".json", ".md", ".txt",
    ".yml", ".yaml", ".toml", ".ini", ".cfg", ".env", ".example", ".css",
    ".html", ".sql", ".sh", ".ps1", ".bat",
}


def _is_excluded(path: Path) -> bool:
    parts = set(path.parts)
    if parts & EXCLUDED_DIR_NAMES:
        return True
    if path.parts[-2:] in {("backend", "data"), ("frontend", "dist")}:
        return True
    if path.name in EXCLUDED_NAMES:
        return True
    return path.suffix.lower() in EXCLUDED_SUFFIXES


def _iter_files(root: Path):
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if _is_excluded(path.relative_to(root)):
            continue
        yield path


def _is_text(path: Path) -> bool:
    if path.suffix.lower() in TEXT_SUFFIXES:
        return True
    # Extensionless files such as Dockerfile / Makefile.
    return path.suffix == ""


def _scan_secrets(root: Path) -> list[tuple[Path, str, int]]:
    findings: list[tuple[Path, str, int]] = []
    for path in _iter_files(root):
        if not _is_text(path):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line_number, line in enumerate(text.splitlines(), start=1):
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append((path, label, line_number))
    return findings


def _stray_artifacts(root: Path) -> list[Path]:
    strays: list[Path] = []
    env_files = [
        path
        for path in root.rglob(".env*")
        if path.is_file()
        and path.name != ".env.example"
        and not path.name.endswith(".example")
    ]
    strays.extend(env_files)
    strays.extend(path for path in root.rglob("*.db") if path.is_file())
    for relative in ("frontend/dist", "backend/data"):
        candidate = root / relative
        if candidate.exists():
            strays.append(candidate)
    return strays


def _report(
    findings: list[tuple[Path, str, int]],
    strays: list[Path],
    *,
    root: Path = REPO_ROOT,
) -> int:
    for path, label, line_number in findings:
        try:
            display = path.relative_to(root)
        except ValueError:
            display = path
        print(f"SECRET[{label}] {display}:{line_number}")
    for path in strays:
        try:
            display = path.relative_to(root)
        except ValueError:
            display = path
        print(f"STRAY {display}")
    if findings or strays:
        print(
            f"\nRefusing to package: {len(findings)} secret finding(s), "
            f"{len(strays)} stray artefact(s)."
        )
        return 1
    print("OK: no secrets and no stray .env/db/dist/data artefacts in the packaged tree.")
    return 0


def _check() -> int:
    # Create a temp staging area identical to what the packager would ship,
    # then scan that. This mirrors the actual package contents.
    with tempfile.TemporaryDirectory(prefix="neuroroute-check-") as tmp:
        staging_root = Path(tmp) / "neuroroute"
        _stage_copy(staging_root)
        return _report(
            _scan_secrets(staging_root),
            _stray_artifacts(staging_root),
            root=staging_root,
        )


def _stage_copy(staging_root: Path) -> None:
    def ignore(directory: str, names: list[str]) -> set[str]:
        ignored: set[str] = set()
        for name in names:
            candidate = Path(directory) / name
            if name in EXCLUDED_DIR_NAMES or name in EXCLUDED_NAMES:
                ignored.add(name)
            elif candidate.suffix.lower() in EXCLUDED_SUFFIXES:
                ignored.add(name)
            elif name == "dist" and candidate.parent.name == "frontend":
                ignored.add(name)
            elif name == "data" and candidate.parent.name == "backend":
                ignored.add(name)
        return ignored

    shutil.copytree(REPO_ROOT, staging_root, ignore=ignore, dirs_exist_ok=True)
    # The staging tree must never contain a real .env.
    env = staging_root / "backend" / ".env"
    if env.exists():
        raise SystemExit("refusing to package: backend/.env exists in the staging tree")


def _package() -> int:
    with tempfile.TemporaryDirectory(prefix="neuroroute-submission-") as tmp:
        staging_root = Path(tmp) / "neuroroute"
        _stage_copy(staging_root)
        code = _report(
            _scan_secrets(staging_root),
            _stray_artifacts(staging_root),
            root=staging_root,
        )
        if code:
            return code
        if ARCHIVE_PATH.exists():
            ARCHIVE_PATH.unlink()
        shutil.make_archive(
            str(ARCHIVE_PATH.with_suffix("")),
            "zip",
            root_dir=staging_root.parent,
            base_dir=staging_root.name,
        )
    print(f"Wrote {ARCHIVE_PATH}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="scan only; do not create a zip")
    args = parser.parse_args(argv)
    return _check() if args.check else _package()


if __name__ == "__main__":
    raise SystemExit(main())
