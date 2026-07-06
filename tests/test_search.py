import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from streamsearch.schema import Document
from streamsearch.search import HybridSearcher, reciprocal_rank_fusion

FIXTURE = Path(__file__).parent / "fixtures" / "mini_corpus.jsonl"


def load_fixture() -> list[Document]:
    docs = []
    with FIXTURE.open(encoding="utf-8") as f:
        for line in f:
            docs.append(Document.from_json(json.loads(line)))
    return docs


@pytest.fixture(scope="module")
def searcher() -> HybridSearcher:
    client = QdrantClient(":memory:")
    s = HybridSearcher(client)
    s.ensure_collection()
    s.add_documents(load_fixture())
    return s


# --- RRF is a pure function; test it without any index -----------------------
def test_rrf_rewards_agreement_across_stages():
    fused = reciprocal_rank_fusion(
        {"dense": ["a", "b", "c"], "bm25": ["b", "a", "d"]}, k=60
    )
    # 'b' is rank1(bm25)+rank2(dense); 'a' is rank1(dense)+rank2(bm25) -> tie-ish,
    # but both should top 'c' and 'd' which appear in only one list.
    assert fused["a"] > fused["c"]
    assert fused["b"] > fused["d"]


def test_rrf_score_formula():
    fused = reciprocal_rank_fusion({"only": ["x", "y"]}, k=60)
    assert fused["x"] == pytest.approx(1 / 61)
    assert fused["y"] == pytest.approx(1 / 62)


# --- hybrid search over a real (in-memory) Qdrant index ----------------------
def test_semantic_query_returns_relevant_doc(searcher):
    results = searcher.search("neural attention for translation", top_k=3)
    ids = [r.id for r in results]
    assert "d1" in ids  # transformer/attention doc should surface
    assert results[0].score > 0


def test_lexical_query_matches_exact_terms(searcher):
    results = searcher.search("Kafka Spark streaming pipeline", top_k=3)
    assert results[0].id == "d3"


def test_results_carry_per_stage_ranks(searcher):
    results = searcher.search("vector search HNSW index", top_k=5)
    top = results[0]
    assert top.id == "d4"
    # at least one stage should have ranked the top result
    assert top.dense_rank is not None or top.bm25_rank is not None


def test_search_renders_titles_from_payload_without_hydration(searcher):
    # Proof/cloud tier: Qdrant holds payloads but the in-memory BM25 metadata
    # map is empty. search() should still render title/text from the payload.
    saved = searcher._meta
    searcher._meta = {}
    try:
        results = searcher.search("neural attention for translation", top_k=3)
        assert results
        assert any(r.title for r in results)
    finally:
        searcher._meta = saved


def test_ingested_doc_becomes_searchable(searcher):
    searcher.add_documents([
        Document(id="new1", title="Quantum computing",
                 text="Qubits leverage superposition and entanglement for computation.")
    ])
    results = searcher.search("superposition entanglement qubits", top_k=3)
    assert "new1" in [r.id for r in results]
