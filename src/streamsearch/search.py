"""Shared hybrid search: BM25 (lexical) + dense (Qdrant) fused with RRF.

Written once here and reused by both tiers:
  - demo tier serves it over a baked-in Qdrant snapshot,
  - proof tier serves it over the Qdrant populated by the Spark job.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Iterable

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from rank_bm25 import BM25Okapi

from .embed import embed_texts
from .schema import EMBED_DIM, QDRANT_COLLECTION

log = logging.getLogger(__name__)

RRF_K = 60  # standard Reciprocal Rank Fusion constant (spec: k = 60)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


@dataclass
class SearchResult:
    id: str
    title: str
    text: str
    score: float           # fused RRF score
    bm25_rank: int | None = None
    dense_rank: int | None = None
    payload: dict = field(default_factory=dict)


def reciprocal_rank_fusion(
    ranked_lists: dict[str, list[str]], k: int = RRF_K
) -> dict[str, float]:
    """Fuse several ranked id-lists into one score map.

    ranked_lists maps a stage name -> ids ordered best-first. RRF score for a
    doc is sum over stages of 1 / (k + rank), rank being 1-based. Pure function,
    unit-tested independently of any index.
    """
    scores: dict[str, float] = {}
    for ids in ranked_lists.values():
        for rank, doc_id in enumerate(ids, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return scores


class HybridSearcher:
    """Holds a Qdrant client for dense search and an in-memory BM25 index.

    BM25 is kept in memory (rank_bm25) built from the same docs indexed in
    Qdrant. `add_documents` keeps both stages in sync so the demo ingest box
    reflects new docs in both lexical and dense results.
    """

    def __init__(self, client: QdrantClient, collection: str = QDRANT_COLLECTION):
        self.client = client
        self.collection = collection
        self._ids: list[str] = []
        self._corpus_tokens: list[list[str]] = []
        self._bm25: BM25Okapi | None = None
        self._meta: dict[str, dict] = {}
        self._last_dense_payloads: dict[str, dict] = {}

    # --- index construction -------------------------------------------------
    def ensure_collection(self) -> None:
        existing = {c.name for c in self.client.get_collections().collections}
        if self.collection not in existing:
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=qmodels.VectorParams(
                    size=EMBED_DIM, distance=qmodels.Distance.COSINE
                ),
            )

    def add_documents(self, docs: Iterable) -> int:
        """Embed + upsert docs to Qdrant and (re)build the BM25 index.

        `docs` are schema.Document instances. Returns count added.
        """
        docs = list(docs)
        if not docs:
            return 0

        vectors = embed_texts([d.embed_input for d in docs])
        points = [
            qmodels.PointStruct(
                id=_qdrant_id(d.id),
                vector=vectors[i].tolist(),
                payload={"doc_id": d.id, "title": d.title, "text": d.text,
                         "source": d.source},
            )
            for i, d in enumerate(docs)
        ]
        self.client.upsert(collection_name=self.collection, points=points)

        for d in docs:
            self._ids.append(d.id)
            self._corpus_tokens.append(tokenize(d.embed_input))
            self._meta[d.id] = {"title": d.title, "text": d.text, "source": d.source}
        self._bm25 = BM25Okapi(self._corpus_tokens)
        log.info("Indexed %d docs (total %d)", len(docs), len(self._ids))
        return len(docs)

    # --- persistence of the lexical (BM25) side -----------------------------
    # Qdrant persists vectors itself (on-disk path or cloud). BM25 lives in
    # memory, so build_index.py exports its state and the app rehydrates it at
    # startup without re-embedding.
    def export_lexical(self) -> dict:
        return {"ids": self._ids, "tokens": self._corpus_tokens, "meta": self._meta}

    def hydrate(self, ids: list[str], tokens: list[list[str]], meta: dict) -> None:
        """Restore the BM25 side from exported state (no embedding/upsert)."""
        self._ids = list(ids)
        self._corpus_tokens = [list(t) for t in tokens]
        self._meta = dict(meta)
        self._bm25 = BM25Okapi(self._corpus_tokens) if self._corpus_tokens else None
        log.info("Hydrated lexical index with %d docs", len(self._ids))

    # --- query --------------------------------------------------------------
    def search(self, query: str, top_k: int = 10, candidates: int = 50) -> list[SearchResult]:
        dense_ids = self._dense_search(query, candidates)
        bm25_ids = self._bm25_search(query, candidates)

        fused = reciprocal_rank_fusion({"dense": dense_ids, "bm25": bm25_ids})
        dense_rank = {doc_id: i + 1 for i, doc_id in enumerate(dense_ids)}
        bm25_rank = {doc_id: i + 1 for i, doc_id in enumerate(bm25_ids)}

        ordered = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
        results = []
        for doc_id, score in ordered:
            # Prefer hydrated BM25 metadata; fall back to the payload Qdrant
            # returned so search works against a bare Qdrant (proof/cloud tier)
            # with no in-memory lexical index.
            meta = self._meta.get(doc_id) or self._last_dense_payloads.get(doc_id, {})
            results.append(
                SearchResult(
                    id=doc_id,
                    title=meta.get("title", ""),
                    text=meta.get("text", ""),
                    score=score,
                    bm25_rank=bm25_rank.get(doc_id),
                    dense_rank=dense_rank.get(doc_id),
                    payload=meta,
                )
            )
        return results

    def _dense_search(self, query: str, limit: int) -> list[str]:
        qvec = embed_texts([query])[0].tolist()
        hits = self.client.search(
            collection_name=self.collection, query_vector=qvec, limit=limit,
            with_payload=True,
        )
        ids = []
        # Cache payloads from this query so search() can render title/text even
        # when the BM25 metadata map is not hydrated.
        self._last_dense_payloads = {}
        for h in hits:
            doc_id = h.payload.get("doc_id", str(h.id))
            ids.append(doc_id)
            self._last_dense_payloads[doc_id] = {
                "title": h.payload.get("title", ""),
                "text": h.payload.get("text", ""),
                "source": h.payload.get("source", ""),
            }
        return ids

    def _bm25_search(self, query: str, limit: int) -> list[str]:
        if self._bm25 is None or not self._ids:
            return []
        scores = self._bm25.get_scores(tokenize(query))
        top = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:limit]
        return [self._ids[i] for i in top if scores[i] > 0]


def _qdrant_id(doc_id: str) -> int:
    """Qdrant point ids must be int or UUID. Hash string ids to a stable int."""
    import hashlib

    return int(hashlib.md5(doc_id.encode()).hexdigest()[:15], 16)
