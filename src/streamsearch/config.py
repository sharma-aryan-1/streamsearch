"""Runtime configuration via environment variables.

Lets the same code run three ways without edits:
  - local embedded Qdrant (default; no accounts needed) for `make demo`,
  - Qdrant Cloud (Option B live tier) by setting QDRANT_URL + QDRANT_API_KEY,
  - the proof-tier container by pointing QDRANT_URL at the local Qdrant service.
"""

from __future__ import annotations

import os
from pathlib import Path

# Repo root (…/streamsearch). config.py is at src/streamsearch/config.py.
REPO_ROOT = Path(__file__).resolve().parents[2]

# Where the baked demo index lives (on-disk Qdrant + BM25 export).
PREBUILT_DIR = Path(os.getenv("PREBUILT_DIR", REPO_ROOT / "app" / "prebuilt"))
QDRANT_LOCAL_PATH = PREBUILT_DIR / "qdrant"
LEXICAL_PATH = PREBUILT_DIR / "lexical.pkl"

CORPUS_PATH = Path(os.getenv("CORPUS_PATH", REPO_ROOT / "data" / "corpus_sample.jsonl"))

# Cloud Qdrant (Option B). If QDRANT_URL is set, the app uses it instead of the
# embedded on-disk client.
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")

# Streamlit -> FastAPI. The UI always talks to the API over HTTP so only one
# process owns the embedded Qdrant (avoids the local-mode single-writer lock).
APP_API_URL = os.getenv("APP_API_URL", "http://localhost:8000")

# Optional: proof-tier demo video embedded in the UI (filled in Phase 4).
VIDEO_URL = os.getenv("VIDEO_URL", "")

# --- Proof tier: Kafka / Redpanda -------------------------------------------
# Host access to the Redpanda broker uses the external listener on :19092;
# services inside the compose network use redpanda:9092.
KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "localhost:19092")

# --- Proof tier: Cassandra --------------------------------------------------
# In the compose network the host is "cassandra"; from the host it's localhost.
CASSANDRA_HOST = os.getenv("CASSANDRA_HOST", "localhost")
CASSANDRA_PORT = int(os.getenv("CASSANDRA_PORT", "9042"))


def make_qdrant_client():
    """Build a QdrantClient for cloud (if QDRANT_URL) or embedded on-disk mode."""
    from qdrant_client import QdrantClient

    if QDRANT_URL:
        return QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
    QDRANT_LOCAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    return QdrantClient(path=str(QDRANT_LOCAL_PATH))
