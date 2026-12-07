#!/usr/bin/env python
"""Build the knowledge-base index from the versioned JSONL seed.

The retriever prefers Qdrant and falls back to a deterministic in-memory numpy
index when qdrant-client is not installed.  Re-run this after editing
``backend/app/seeds/kb_seed.jsonl`` so the persistent index picks up changes.
"""

from __future__ import annotations

import argparse
import asyncio
import shutil
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import retrieval  # noqa: E402
from app.nodes.retriever import (  # noqa: E402
    LocalRetriever,
    load_seed_documents,
)


def _clear_index(path: str) -> None:
    if path in (":memory:", "memory", ""):
        return
    target = Path(path)
    if not target.is_absolute():
        target = BACKEND_ROOT / target
    if target.exists():
        print(f"Removing existing index at {target}")
        shutil.rmtree(target, ignore_errors=True)


async def _seed(args: argparse.Namespace) -> int:
    if args.rebuild:
        _clear_index(args.qdrant_path or retrieval.qdrant_path)

    documents = load_seed_documents(args.seed_path)
    if not documents:
        print(f"No documents found at {args.seed_path}")
        return 1

    retriever = LocalRetriever(
        documents=documents,
        path=args.qdrant_path or retrieval.qdrant_path,
        collection=args.collection or retrieval.collection,
    )
    await retriever.ensure_index()
    print(
        f"Indexed {len(documents)} documents into "
        f"'{retriever.collection}' using the {retriever._backend} backend."
    )

    if args.query:
        result = await retriever.search(args.query, top_k=args.top_k)
        if result.error:
            print(f"Query failed: {result.error}")
            return 1
        print(f"\nTop {len(result.chunks)} matches for {args.query!r}:")
        for chunk in result.chunks:
            print(f"  {chunk.score:.4f}  {chunk.id}  {chunk.title}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--seed-path",
        default=None,
        help="JSONL seed file (default: backend/app/seeds/kb_seed.jsonl)",
    )
    parser.add_argument("--qdrant-path", default=None)
    parser.add_argument("--collection", default=None)
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="delete the existing local index before seeding",
    )
    parser.add_argument("--query", default=None, help="optional smoke query")
    args = parser.parse_args(argv)
    args.seed_path = args.seed_path or retrieval.seed_path
    return asyncio.run(_seed(args))


if __name__ == "__main__":
    raise SystemExit(main())
