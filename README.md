---
title: StreamSearch
emoji: 🔎
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

<!-- The YAML block above configures the Hugging Face Space (Docker SDK). It is
     ignored by normal Markdown viewers. See DEPLOY.md. -->

# StreamSearch — Real-Time Semantic Search over a Streaming Corpus

> **🔗 [Live demo](https://huggingface.co/spaces/sharmaaryan/streamsearch)** · **📹 Pipeline video:** _add the link here after recording — see [scripts/record_demo.md](scripts/record_demo.md)_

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
.venv\Scripts\python.exe -m pytest -q                 # tests

# Run the live demo locally (builds the index once, then FastAPI + Streamlit):
.venv\Scripts\python.exe scripts\build_index.py
.venv\Scripts\python.exe app\dev.py                   # UI at http://localhost:8501
```

> **Note:** built and pinned for **Python 3.11**. `make` targets mirror these
> commands and run on the Linux demo/proof hosts; on Windows either install
> `make` or run the `.venv\Scripts\python.exe ...` commands directly.

## Configuration (env vars)

The same app runs embedded-local or against managed cloud services (Option B)
with no code changes:

| Variable | Default | Purpose |
|---|---|---|
| `QDRANT_URL` / `QDRANT_API_KEY` | _unset_ | If set, use **Qdrant Cloud**; else embedded on-disk Qdrant baked into the image |
| `PREBUILT_DIR` | `app/prebuilt` | Where the baked index lives |
| `CORPUS_PATH` | `data/corpus_sample.jsonl` | Source corpus for `build_index.py` |
| `APP_API_URL` | `http://localhost:8000` | Where the Streamlit UI reaches the FastAPI service |
| `VIDEO_URL` | _unset_ | Proof-tier video embedded in the UI (Phase 4) |

## Deploy the live demo

The self-contained Docker image bakes the index in, so the Space is never empty
after a restart. See **[DEPLOY.md](DEPLOY.md)** for one-time Hugging Face Spaces
setup (needs a free HF account). No cloud services are required for the Phase 1
demo; the Qdrant Cloud / Astra / Kafka wiring comes online in Phases 2–3.

## Demo video

<!-- After recording (see scripts/record_demo.md), either:
     1) commit docs/demo.mp4 and reference it here, or
     2) paste an unlisted YouTube/Loom link below and set VIDEO_URL for the UI. -->

_Pipeline walkthrough coming soon — recorded with the shot list in
[scripts/record_demo.md](scripts/record_demo.md). It shows the producer → Kafka
→ Spark → Cassandra + Qdrant flow, a live query returning a just-streamed
document, and the demo site's ingest box updating results._

Unify check — run the **same** hybrid search stack over the live streamed index:

```bash
python scripts/query_proof.py "support vector machine kernels"
```

## Proof tier (local streaming stack)

```bash
docker compose up -d                       # infra: Redpanda + Cassandra + Qdrant (+ console UI :8080)
python producer/produce.py --limit 300     # stream corpus rows into the `documents` topic
docker compose --profile stream up --build spark-job   # Spark: Kafka -> embed -> Cassandra + Qdrant
```

Redpanda is a Kafka-API-compatible broker (lighter than Kafka+Zookeeper for a
local build). The producer keys each message by document id and serializes the
record as JSON.

The Spark Structured Streaming job (`streaming/spark_job.py`) reads the topic
and, in a `foreachBatch` handler, **embeds the whole micro-batch once** (shared
`embed.py`, never a per-row UDF), writes raw docs + metadata to **Cassandra**
(plain `cassandra-driver`), and upserts vectors to **Qdrant**. Delivery is
**at-least-once** (checkpointed); Cassandra/Qdrant writes are idempotent on
document id, so replays are harmless. It runs containerized (`Dockerfile.spark`,
Python 3.11 + pip `pyspark` + the Kafka connector jars baked into the Ivy cache)
so no host-side Spark/Hadoop setup is needed. `AVAILABLE_NOW=true` (default)
drains the backlog and exits; set it false for continuous ~5 s micro-batches.

Ports: Qdrant is on host **6533** (remapped from 6333 to avoid clashing with
other local Qdrant instances).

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
- [x] Phase 1 — demo tier built (FastAPI + Streamlit, baked index, Docker); deploy via DEPLOY.md
- [x] Phase 2 — Kafka (Redpanda) broker + producer streaming the corpus
- [x] Phase 3 — Spark Structured Streaming → Cassandra + Qdrant (containerized)
- [~] Phase 4 — unify done (`scripts/query_proof.py`); video recording pending (see `scripts/record_demo.md`)
- [ ] Phase 5 — tests, README, polish
