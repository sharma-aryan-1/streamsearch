"""Loads the baked index into a HybridSearcher, owned by the FastAPI process.

The embedded on-disk Qdrant is single-writer, so exactly one process (the API)
opens it; the Streamlit UI talks to the API over HTTP.
"""

from __future__ import annotations

import logging
import pickle
import sys
from functools import lru_cache
from pathlib import Path

# Make src/ importable whether run from repo root or the app/ dir.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from streamsearch import config
from streamsearch.schema import Document
from streamsearch.search import HybridSearcher

log = logging.getLogger("service")


@lru_cache(maxsize=1)
def get_searcher() -> HybridSearcher:
    """Open the baked Qdrant index and rehydrate BM25. Cached per process."""
    client = config.make_qdrant_client()
    searcher = HybridSearcher(client)
    searcher.ensure_collection()

    if config.LEXICAL_PATH.exists():
        with config.LEXICAL_PATH.open("rb") as f:
            state = pickle.load(f)
        searcher.hydrate(state["ids"], state["tokens"], state["meta"])
    else:
        log.warning("No lexical export at %s; BM25 stage is empty until ingest.",
                    config.LEXICAL_PATH)
    return searcher


def ingest_document(title: str, text: str) -> str:
    """Embed + index a pasted document so it is immediately searchable.

    On the hosted tier this runs the embedding synchronously (the documented
    fallback path); the true Kafka->Spark route is the proof tier.
    """
    import hashlib

    searcher = get_searcher()
    doc_id = "user:" + hashlib.md5(f"{title}\n{text}".encode()).hexdigest()[:12]
    searcher.add_documents([Document(id=doc_id, title=title, text=text,
                                     source="user_ingest")])
    return doc_id
