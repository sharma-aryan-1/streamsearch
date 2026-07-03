"""FastAPI service: hybrid search + interactive ingest over the baked index.

Resume bullet: "hybrid retrieval ... exposed through a FastAPI service."
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel, Field

from service import get_searcher, ingest_document

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Open the index and load the embedding model once at startup.
    get_searcher()
    yield


app = FastAPI(title="StreamSearch", version="0.1.0",
              description="Real-time hybrid semantic search (BM25 + dense + RRF).",
              lifespan=lifespan)


class SearchHit(BaseModel):
    id: str
    title: str
    text: str
    score: float
    bm25_rank: int | None = None
    dense_rank: int | None = None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchHit]


class IngestRequest(BaseModel):
    title: str = Field("", description="Optional document title")
    text: str = Field(..., min_length=1, description="Document body to index")


class IngestResponse(BaseModel):
    id: str
    indexed: bool = True


@app.get("/health")
def health() -> dict:
    s = get_searcher()
    return {"status": "ok", "documents": len(s._ids)}


@app.get("/search", response_model=SearchResponse)
def search(q: str, top_k: int = 10) -> SearchResponse:
    hits = get_searcher().search(q, top_k=top_k)
    return SearchResponse(
        query=q,
        results=[
            SearchHit(id=h.id, title=h.title, text=h.text, score=h.score,
                      bm25_rank=h.bm25_rank, dense_rank=h.dense_rank)
            for h in hits
        ],
    )


@app.post("/ingest", response_model=IngestResponse)
def ingest(req: IngestRequest) -> IngestResponse:
    doc_id = ingest_document(req.title, req.text)
    return IngestResponse(id=doc_id)
