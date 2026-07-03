# StreamSearch — Real-Time Semantic Search over a Streaming Corpus

> **🔗 Live demo:** _coming in Phase 1_ · **📹 Pipeline video:** _coming in Phase 4_

Documents stream through **Kafka**, are processed and embedded by **Spark
Structured Streaming**, and land in **Cassandra** (metadata) and a **Qdrant**
vector database (embeddings) for continuous indexing. Hybrid search — BM25 +
dense embeddings fused with Reciprocal Rank Fusion — is served over the live
index through a FastAPI + Streamlit app.

## Deployment model — unified live site over managed free tiers

One clickable site a recruiter can actually use, backed by **real** managed
infrastructure on free tiers:

- **Live tier** — FastAPI + Streamlit app (Render / HF Spaces) over **Qdrant
  Cloud** (vectors) and **DataStax Astra** (Cassandra metadata). The ingest box
  publishes to **real Confluent/Redpanda Cloud Kafka**; a small always-on
  consumer writes to Cassandra + Qdrant, so a pasted document genuinely flows
  through Kafka → store → search results. *(Phases 1–3)*
- **Proof tier** — the full **Spark Structured Streaming** job (the one piece
  with no free always-on host) runs against the same stack via local
  `docker compose`, captured on video. This makes the Spark resume bullet
  literally true. *(Phases 3–4)*

The shared embedding + search core (`src/streamsearch/`) is written once and
used by both the live consumer and the Spark job.

## Architecture

```
                      ┌───────── shared core (src/streamsearch) ──────────┐
                      │  embed.py · search.py (BM25+dense+RRF k=60) · schema │
                      └───────────────┬───────────────────┬────────────────┘
 ingest box ─┐                        │                   │
             ▼                        ▼                   ▼
   Kafka (Confluent/Redpanda Cloud)   │        LIVE: small consumer worker
             │                        │          ├─→ Astra (Cassandra) metadata
             ├──────────────────────► │          └─→ Qdrant Cloud   vectors
             │                        │
   PROOF: Spark Structured Streaming (docker compose, foreachBatch: embed once)
             └─────────────────────────────► same Cassandra + Qdrant
                                                     │
                          FastAPI /search /ingest  ·  Streamlit UI  (Render/HF)
```

## Quickstart (local, Windows)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pytest -q          # Phase 0 tests
```

> **Note:** built and pinned for **Python 3.11**. `make` targets mirror these
> commands and run on the Linux demo/proof hosts; on Windows either install
> `make` or run the `.venv\Scripts\python.exe ...` commands directly.

## Corpus

`data/corpus_sample.jsonl` — a fixed set of **3,000 arXiv abstracts** (ML/CS)
built from the `CShorten/ML-ArXiv-Papers` Hugging Face dataset via
`scripts/fetch_corpus.py` and committed for reproducibility. (We use the HF
mirror because the live arXiv API rate-limits bursty fetches with HTTP 429.)
The demo is never empty. `datasets` is a build-time-only dependency.

## Scope (honest notes)

Single-broker Redpanda, single-node Cassandra, at-least-once micro-batch
delivery. This is a portfolio piece, not a production platform.

## Status

- [x] Phase 0 — shared search core + tests
- [ ] Phase 1 — demo tier deployed (live URL)
- [ ] Phase 2 — Kafka + producer
- [ ] Phase 3 — Spark → Cassandra + Qdrant
- [ ] Phase 4 — unify + record video
- [ ] Phase 5 — tests, README, polish
