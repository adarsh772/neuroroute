"""Local vector retrieval node.

The retriever uses Qdrant in local mode with sentence-transformers embeddings.
Both dependencies are lazy-loaded so unit tests can inject fakes without
downloading model weights or requiring the Qdrant package.

Security note: retrieved chunks are formatted inside an explicit
``<retrieved_context>`` block and HTML-escaped so a document cannot break out
of the delimiter and issue instructions to the answering model.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import time
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel, Field

from app.config import retrieval
from app.core.embeddings import cosine_similarity, get_embedder
from app.schemas.trace import NodeTiming

logger = logging.getLogger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Knowledge base
# ---------------------------------------------------------------------------


class KnowledgeDoc(BaseModel):
    id: str
    title: str
    text: str
    source: str = "neuroroute-sample-kb"
    tags: list[str] = Field(default_factory=list)


SAMPLE_KB: list[KnowledgeDoc] = [
    KnowledgeDoc(
        id="quantum-bell",
        title="Bell inequality and quantum entanglement",
        text=(
            "Entanglement means two or more particles share a joint quantum "
            "state that cannot be factored into independent states. Bell "
            "inequalities bound correlations that can be explained by local "
            "hidden variables. Quantum mechanics predicts, and experiments "
            "observe, violations of the Clauser-Horne-Shimony-Holt (CHSH) "
            "bound of 2 for a suitable measurement setting. The Tsirelson "
            "bound for the CHSH quantity is 2*sqrt(2), approximately 2.828."
        ),
        tags=["quantum", "physics"],
    ),
    KnowledgeDoc(
        id="cap-theorem",
        title="CAP theorem",
        text=(
            "The CAP theorem states that a distributed data store can "
            "simultaneously provide at most two of consistency, availability, "
            "and partition tolerance. Since network partitions are unavoidable "
            "in real systems, designers usually choose between consistency and "
            "availability during a partition. PACELC extends CAP by also "
            "describing latency versus consistency trade-offs when the system "
            "is healthy."
        ),
        tags=["distributed-systems"],
    ),
    KnowledgeDoc(
        id="http-caching",
        title="HTTP caching",
        text=(
            "HTTP caching reduces latency and origin load. Cache-Control "
            "directives such as max-age, s-maxage, no-store, and "
            "must-revalidate control freshness. ETag and Last-Modified enable "
            "conditional requests using If-None-Match or If-Modified-Since. A "
            "shared cache must honour private responses and Vary headers."
        ),
        tags=["http", "networking"],
    ),
    KnowledgeDoc(
        id="sql-vs-nosql",
        title="SQL versus NoSQL databases",
        text=(
            "Relational databases provide schema enforcement, joins, and "
            "transactional guarantees through ACID properties. NoSQL systems "
            "trade some of those guarantees for horizontal scale, flexible "
            "schemas, or specialised access patterns. Document stores, "
            "key-value stores, wide-column stores, and graph databases each "
            "fit different workloads."
        ),
        tags=["database", "architecture"],
    ),
    KnowledgeDoc(
        id="python-asyncio",
        title="Python asyncio",
        text=(
            "asyncio is a single-threaded cooperative concurrency library. "
            "Coroutines are declared with async def and awaited with await. "
            "Blocking CPU work belongs in a thread or process pool via "
            "asyncio.to_thread or run_in_executor. asyncio.gather runs "
            "awaitables concurrently, while TaskGroup provides structured "
            "concurrency in modern Python versions."
        ),
        tags=["python", "concurrency"],
    ),
    KnowledgeDoc(
        id="docker-containers",
        title="Docker containers",
        text=(
            "A container packages an application with its user-space "
            "dependencies and shares the host kernel. Images are built from "
            "layers described in a Dockerfile; containers are running "
            "instances of images. Namespaces isolate processes, networking, "
            "and filesystems, while cgroups limit CPU and memory."
        ),
        tags=["docker", "infrastructure"],
    ),
    KnowledgeDoc(
        id="prompt-injection",
        title="Prompt injection",
        text=(
            "Prompt injection occurs when untrusted content tries to override "
            "the intended instructions of a language model. Defences include "
            "separating trusted instructions from untrusted data, wrapping "
            "retrieved content in explicit delimiters, least-privilege tool "
            "access, output validation, and treating model output as data "
            "rather than executable commands."
        ),
        tags=["security", "llm"],
    ),
    KnowledgeDoc(
        id="rag",
        title="Retrieval-augmented generation",
        text=(
            "Retrieval-augmented generation (RAG) retrieves relevant documents "
            "from an external index and inserts them into the model context. "
            "A typical pipeline embeds documents, stores vectors in a vector "
            "database, embeds the query, retrieves the nearest neighbours, and "
            "conditions generation on the retrieved passages. RAG can reduce "
            "hallucination but does not eliminate it."
        ),
        tags=["llm", "retrieval"],
    ),
    KnowledgeDoc(
        id="transformer-attention",
        title="Transformer self-attention",
        text=(
            "Self-attention projects each token into query, key, and value "
            "vectors. Scaled dot-product attention computes softmax(QK^T / "
            "sqrt(d_k)) V, allowing each position to attend to other "
            "positions. Multi-head attention runs several attention functions "
            "in parallel. Causal masking prevents a decoder from attending to "
            "future tokens."
        ),
        tags=["machine-learning", "transformer"],
    ),
    KnowledgeDoc(
        id="tls-rsa",
        title="TLS and RSA",
        text=(
            "TLS protects network traffic with authenticated key exchange, "
            "confidentiality, and integrity. Modern TLS typically uses "
            "ephemeral Diffie-Hellman for forward secrecy and certificates to "
            "authenticate the server. RSA is an asymmetric cryptosystem based "
            "on modular exponentiation; it is often used for signatures rather "
            "than bulk encryption."
        ),
        tags=["security", "cryptography"],
    ),
    KnowledgeDoc(
        id="p-values",
        title="p-values",
        text=(
            "A p-value is the probability of observing data at least as "
            "extreme as the observed data, assuming the null hypothesis is "
            "true. It is not the probability that the null hypothesis is true. "
            "A small p-value indicates evidence against the null hypothesis, "
            "but statistical significance does not by itself imply practical "
            "importance."
        ),
        tags=["statistics"],
    ),
    KnowledgeDoc(
        id="big-o",
        title="Big-O notation",
        text=(
            "Big-O notation describes an upper bound on an algorithm's growth "
            "rate as input size grows. Common classes include O(1), O(log n), "
            "O(n), O(n log n), O(n^2), and O(2^n). It ignores constant factors "
            "and lower-order terms, so it is useful for comparing asymptotic "
            "scalability rather than exact runtime."
        ),
        tags=["algorithms", "computer-science"],
    ),
]


def _resolve_seed_path(path: str) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    backend_candidate = _BACKEND_ROOT / candidate
    if backend_candidate.exists():
        return backend_candidate
    return Path.cwd() / candidate


def load_seed_documents(path: str | None = None) -> list[KnowledgeDoc]:
    """Load the JSONL knowledge base, skipping malformed lines."""

    resolved = _resolve_seed_path(path or retrieval.seed_path)
    if not resolved.exists():
        return []
    documents: list[KnowledgeDoc] = []
    for line in resolved.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            payload = json.loads(line)
            documents.append(KnowledgeDoc.model_validate(payload))
        except Exception as exc:
            logger.warning("Skipping bad KB line in %s: %s", resolved, exc)
    return documents


def default_documents() -> list[KnowledgeDoc]:
    """Seed documents from disk, falling back to the built-in sample KB."""

    if retrieval.seed_on_startup:
        seeded = load_seed_documents()
        if seeded:
            return seeded
    return list(SAMPLE_KB)


# ---------------------------------------------------------------------------
# Result models
# ---------------------------------------------------------------------------


class RetrievedChunk(BaseModel):
    id: str
    title: str
    source: str
    text: str
    score: float


class RetrievalResult(BaseModel):
    chunks: list[RetrievedChunk] = Field(default_factory=list)
    context: str = ""
    top_k: int
    collection: str
    latency_ms: float = Field(default=0.0, ge=0.0)
    error: str | None = None


# ---------------------------------------------------------------------------
# Lazy dependency loaders (monkeypatchable in tests)
# ---------------------------------------------------------------------------


def _load_embedder(model_name: str) -> Any:
    # ``get_embedder`` prefers sentence-transformers and transparently falls
    # back to the dependency-free hashing embedder when it is not installed.
    return get_embedder(model_name)


def _load_qdrant_client(path: str) -> Any:
    from qdrant_client import QdrantClient

    if path in (":memory:", "memory", ""):
        return QdrantClient(location=":memory:")
    return QdrantClient(path=path)


def _load_qdrant_models() -> dict[str, Any]:
    from qdrant_client.models import Distance, PointStruct, VectorParams

    return {
        "Distance": Distance,
        "PointStruct": PointStruct,
        "VectorParams": VectorParams,
    }


def _to_list(vector: Any) -> list[float]:
    if hasattr(vector, "tolist"):
        return vector.tolist()
    return list(vector)


# ---------------------------------------------------------------------------
# Context formatting
# ---------------------------------------------------------------------------


def _snippet(text: str, limit: int = 240) -> str:
    """Trim a chunk at a word boundary and keep the UI suffix consistent."""

    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[:limit]
    boundary = cut.rfind(" ")
    if boundary >= max(1, int(limit * 0.6)):
        cut = cut[:boundary]
    return f"{cut.rstrip(' ,.;:-')}..."


def format_context(
    chunks: list[RetrievedChunk],
    *,
    max_chunk_chars: int = 1200,
    max_context_chars: int = 6000,
) -> str:
    """Format chunks inside a prompt-injection-safe XML block."""

    if not chunks:
        return ""

    per_doc_budget = max(80, max_context_chars // len(chunks))
    documents: list[str] = []
    for chunk in chunks:
        limit = min(max_chunk_chars, per_doc_budget)
        text = chunk.text[:limit]
        if len(chunk.text) > limit:
            text = text.rstrip() + "..."
        safe_text = html.escape(text, quote=True)
        safe_source = html.escape(chunk.source, quote=True)
        safe_title = html.escape(chunk.title, quote=True)
        documents.append(
            f'  <document source="{safe_source}" title="{safe_title}">'
            f"{safe_text}</document>"
        )

    return "<retrieved_context>\n" + "\n".join(documents) + "\n</retrieved_context>"


# ---------------------------------------------------------------------------
# Retriever
# ---------------------------------------------------------------------------


class LocalRetriever:
    """Lazy local Qdrant retriever with injectable dependencies for tests."""

    def __init__(
        self,
        *,
        documents: list[KnowledgeDoc] | None = None,
        client: Any | None = None,
        embedder: Any | None = None,
        path: str | None = None,
        collection: str | None = None,
        embedding_model: str | None = None,
        top_k: int | None = None,
        score_threshold: float | None = None,
        max_chunk_chars: int | None = None,
        max_context_chars: int | None = None,
    ) -> None:
        self.documents = (
            documents if documents is not None else default_documents()
        )
        self._client = client
        self._embedder = embedder
        self.path = path or retrieval.qdrant_path
        self.collection = collection or retrieval.collection
        self.embedding_model = embedding_model or retrieval.embedding_model
        self.top_k = top_k or retrieval.top_k
        self.score_threshold = (
            retrieval.score_threshold
            if score_threshold is None
            else score_threshold
        )
        self.max_chunk_chars = max_chunk_chars or retrieval.max_chunk_chars
        self.max_context_chars = max_context_chars or retrieval.max_context_chars
        self._initialized = False
        self._lock = asyncio.Lock()
        self._backend = "uninitialized"
        self._matrix: np.ndarray | None = None

    async def _ensure_embedder(self) -> Any:
        if self._embedder is None:
            self._embedder = await asyncio.to_thread(
                _load_embedder, self.embedding_model
            )
        return self._embedder

    def _build_numpy_index(self, vectors: list[list[float]]) -> None:
        self._matrix = np.asarray(vectors, dtype=np.float32)
        norms = np.linalg.norm(self._matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self._matrix = self._matrix / norms
        self._backend = "numpy"

    async def ensure_index(self) -> None:
        if self._initialized:
            return
        async with self._lock:
            if self._initialized:
                return

            embedder = await self._ensure_embedder()

            # Prefer Qdrant only when it is available (or explicitly injected).
            if self._client is None:
                try:
                    self._client = await asyncio.to_thread(
                        _load_qdrant_client, self.path
                    )
                except Exception as exc:  # qdrant-client not installed
                    logger.info(
                        "Qdrant unavailable (%s); using in-memory numpy index",
                        type(exc).__name__,
                    )
                    self._client = None

            texts = [doc.text for doc in self.documents]
            vectors = await asyncio.to_thread(
                self._embedder.encode,
                texts,
                normalize_embeddings=True,
            )
            vectors = [_to_list(vector) for vector in vectors]

            vector_size = len(vectors[0]) if vectors else 384
            dimension_getter = getattr(
                self._embedder, "get_sentence_embedding_dimension", None
            )
            if callable(dimension_getter):
                try:
                    vector_size = int(dimension_getter())
                except Exception:
                    pass

            if self._client is None:
                self._build_numpy_index(vectors)
                self._initialized = True
                return

            qdrant_models = _load_qdrant_models()
            distance = getattr(
                qdrant_models["Distance"], "COSINE", "Cosine"
            )
            vector_params = qdrant_models["VectorParams"](
                size=vector_size, distance=distance
            )

            collection_exists = False
            try:
                self._client.get_collection(self.collection)
                collection_exists = True
            except Exception:
                collection_exists = False

            if not collection_exists:
                self._client.create_collection(
                    collection_name=self.collection,
                    vectors_config=vector_params,
                )

            points = [
                qdrant_models["PointStruct"](
                    id=str(uuid.uuid5(uuid.NAMESPACE_URL, doc.id)),
                    vector=vector,
                    payload={
                        "doc_id": doc.id,
                        "title": doc.title,
                        "text": doc.text,
                        "source": doc.source,
                        "tags": doc.tags,
                    },
                )
                for doc, vector in zip(self.documents, vectors)
            ]
            if points:
                self._client.upsert(
                    collection_name=self.collection,
                    points=points,
                )

            self._initialized = True

    async def search(
        self,
        query: str,
        *,
        top_k: int | None = None,
        score_threshold: float | None = None,
    ) -> RetrievalResult:
        started = time.perf_counter()
        limit = top_k or self.top_k
        threshold = (
            self.score_threshold if score_threshold is None else score_threshold
        )

        try:
            await self.ensure_index()
            query_vectors = await asyncio.to_thread(
                self._embedder.encode,
                [query],
                normalize_embeddings=True,
            )
            query_vector = _to_list(query_vectors[0])
            if self._backend == "numpy" and self._matrix is not None:
                chunks = self._numpy_search(query_vector, limit, threshold)
            else:
                hits = await asyncio.to_thread(
                    self._client.search,
                    collection_name=self.collection,
                    query_vector=query_vector,
                    limit=limit,
                    with_payload=True,
                    score_threshold=threshold,
                )
                chunks = [self._hit_to_chunk(hit) for hit in hits]
                chunks = [chunk for chunk in chunks if chunk is not None]
            context = format_context(
                chunks,
                max_chunk_chars=self.max_chunk_chars,
                max_context_chars=self.max_context_chars,
            )
            return RetrievalResult(
                chunks=chunks,
                context=context,
                top_k=limit,
                collection=self.collection,
                latency_ms=(time.perf_counter() - started) * 1000.0,
            )
        except Exception as exc:
            logger.warning("Retrieval failed: %s", exc)
            return RetrievalResult(
                top_k=limit,
                collection=self.collection,
                latency_ms=(time.perf_counter() - started) * 1000.0,
                error=str(exc),
            )

    def _numpy_search(
        self,
        query_vector: list[float],
        limit: int,
        threshold: float,
    ) -> list[RetrievedChunk]:
        """Cosine search over the in-memory embedding matrix."""

        assert self._matrix is not None
        query = np.asarray(query_vector, dtype=np.float32)
        norm = float(np.linalg.norm(query))
        if norm > 0:
            query = query / norm
        scores = self._matrix @ query
        order = np.argsort(scores)[::-1]
        chunks: list[RetrievedChunk] = []
        for index in order:
            score = float(scores[int(index)])
            if score < threshold:
                continue
            document = self.documents[int(index)]
            chunks.append(
                RetrievedChunk(
                    id=document.id,
                    title=document.title,
                    source=document.source,
                    text=document.text,
                    score=round(score, 4),
                )
            )
            if len(chunks) >= limit:
                break
        return chunks

    def _hit_to_chunk(self, hit: Any) -> RetrievedChunk | None:
        payload = getattr(hit, "payload", None) or {}
        if not isinstance(payload, Mapping):
            payload = {}
        text = payload.get("text")
        if not isinstance(text, str) or not text:
            return None
        return RetrievedChunk(
            id=str(payload.get("doc_id") or getattr(hit, "id", "")),
            title=str(payload.get("title") or "Untitled"),
            source=str(payload.get("source") or "unknown"),
            text=text,
            score=float(getattr(hit, "score", 0.0) or 0.0),
        )


# ---------------------------------------------------------------------------
# Module-level default retriever and node
# ---------------------------------------------------------------------------

_default_retriever: LocalRetriever | None = None


def get_retriever() -> LocalRetriever:
    global _default_retriever
    if _default_retriever is None:
        _default_retriever = LocalRetriever()
    return _default_retriever


def set_retriever(retriever: LocalRetriever | None) -> None:
    """Replace the default retriever (used by tests and app startup)."""

    global _default_retriever
    _default_retriever = retriever


async def retrieve(
    query: str,
    *,
    top_k: int | None = None,
    score_threshold: float | None = None,
) -> RetrievalResult:
    return await get_retriever().search(
        query,
        top_k=top_k,
        score_threshold=score_threshold,
    )


async def retriever_node(state: Mapping[str, Any]) -> dict[str, Any]:
    """Retrieve context when the estimator requested RAG."""

    started = time.perf_counter()
    started_at = datetime.now(timezone.utc)
    needs_rag = bool(state.get("needs_rag", False))
    prompt = str(state.get("prompt", ""))

    if not needs_rag:
        timing = NodeTiming(
            node="retriever",
            status="skipped",
            started_at=started_at,
            duration_ms=(time.perf_counter() - started) * 1000.0,
        )
        return {
            "retrieved_context": "",
            "retrieval_sources": [],
            "citations": [],
            "used_rag": False,
            "node_timings": [timing],
        }

    result = await retrieve(prompt)
    duration_ms = (time.perf_counter() - started) * 1000.0
    status = "error" if result.error else "ok"

    timing = NodeTiming(
        node="retriever",
        status=status,
        started_at=started_at,
        duration_ms=duration_ms,
        error=result.error,
        metadata={
            "hits": len(result.chunks),
            "top_k": result.top_k,
            "collection": result.collection,
            "score_threshold": round(float(retrieval.score_threshold), 4),
            "scores": [round(chunk.score, 4) for chunk in result.chunks],
        },
    )

    citations = [
        {
            "id": chunk.id,
            "title": chunk.title,
            "source": chunk.source,
            "score": round(chunk.score, 4),
            "snippet": _snippet(chunk.text),
        }
        for chunk in result.chunks
    ]
    return {
        "retrieved_context": result.context,
        "retrieval_sources": [
            chunk.model_dump() for chunk in result.chunks
        ],
        "citations": citations,
        "used_rag": bool(result.chunks),
        "node_timings": [timing],
        "error": result.error,
    }


__all__ = [
    "KnowledgeDoc",
    "LocalRetriever",
    "RetrievalResult",
    "RetrievedChunk",
    "SAMPLE_KB",
    "default_documents",
    "format_context",
    "get_retriever",
    "load_seed_documents",
    "retrieve",
    "retriever_node",
    "set_retriever",
]
