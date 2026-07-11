"""Streamlit UI for StreamSearch. Talks to the FastAPI service over HTTP.

Search box with ranked results + per-stage scores, an interactive ingest box,
an architecture diagram, and a slot for the proof-tier video (Phase 4).
"""

from __future__ import annotations

import os

import requests
import streamlit as st

API = os.getenv("APP_API_URL", "http://localhost:8000")
VIDEO_URL = os.getenv("VIDEO_URL", "")

st.set_page_config(page_title="StreamSearch", page_icon="🔎", layout="wide")

st.title("🔎 StreamSearch")
st.caption(
    "Real-time semantic search over a streaming corpus — hybrid retrieval "
    "(BM25 + dense embeddings, fused with Reciprocal Rank Fusion)."
)

# --- health / doc count ------------------------------------------------------
try:
    h = requests.get(f"{API}/health", timeout=10).json()
    st.success(f"Index live · {h.get('documents', '?')} documents")
except Exception as e:  # noqa: BLE001
    st.error(f"Cannot reach API at {API}: {e}")

tab_search, tab_ingest, tab_arch = st.tabs(["Search", "Ingest a document", "Architecture"])

# --- search ------------------------------------------------------------------
with tab_search:
    q = st.text_input("Search the corpus", placeholder="e.g. graph neural networks")
    top_k = st.slider("Results", 3, 20, 10)
    if q:
        try:
            resp = requests.get(f"{API}/search", params={"q": q, "top_k": top_k},
                                timeout=30).json()
            results = resp.get("results", [])
            if not results:
                st.info("No results.")
            for i, r in enumerate(results, 1):
                with st.container(border=True):
                    st.markdown(f"**{i}. {r['title'] or '(untitled)'}**")
                    st.write(r["text"][:400] + ("…" if len(r["text"]) > 400 else ""))
                    st.caption(
                        f"RRF score {r['score']:.4f} · "
                        f"dense rank {r['dense_rank']} · bm25 rank {r['bm25_rank']} · "
                        f"id `{r['id']}`"
                    )
        except Exception as e:  # noqa: BLE001
            st.error(f"Search failed: {e}")

# --- ingest ------------------------------------------------------------------
with tab_ingest:
    st.write(
        "Paste any text. It is embedded and indexed live, then appears in "
        "search results within seconds."
    )
    title = st.text_input("Title (optional)")
    text = st.text_area("Document text", height=160)
    if st.button("Ingest & index", type="primary", disabled=not text.strip()):
        try:
            r = requests.post(f"{API}/ingest",
                              json={"title": title, "text": text}, timeout=60).json()
            st.success(f"Indexed as `{r['id']}`. Try searching for a phrase from it.")
        except Exception as e:  # noqa: BLE001
            st.error(f"Ingest failed: {e}")

# --- architecture ------------------------------------------------------------
with tab_arch:
    st.markdown(
        """
### How it works
Documents stream through **Kafka**, are embedded by **Spark Structured
Streaming**, and land in **Cassandra** (metadata) + **Qdrant** (vectors).
Hybrid search (BM25 + dense, fused via RRF) is served through this app.
"""
    )
    st.code(
        "producer → Kafka → Spark (foreachBatch: embed once)\n"
        "                       ├─→ Cassandra (metadata)\n"
        "                       └─→ Qdrant   (384-d MiniLM vectors)\n"
        "                                  │\n"
        "        BM25 + dense + RRF (k=60) → FastAPI /search /ingest → this UI",
        language="text",
    )
    if VIDEO_URL:
        st.video(VIDEO_URL)
    else:
        st.info("📹 Proof-tier pipeline walkthrough: see docs/demo.mp4 in the repo "
                "(set VIDEO_URL to embed it here).")
