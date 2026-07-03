"""Shared embedding: load the small model ONCE, embed in batches.

The model is a module-level singleton. It must never be reloaded per document
(spec, Phase 0 and Phase 3 gotcha). Both the demo tier and the Spark foreachBatch
handler import `embed_texts` from here.
"""

from __future__ import annotations

import logging
from functools import lru_cache

import numpy as np

from .schema import MODEL_NAME, EMBED_DIM

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_model():
    """Load and cache the sentence-transformer. Logged so we can prove single-load."""
    from sentence_transformers import SentenceTransformer

    log.info("Loading embedding model %s (one-time)", MODEL_NAME)
    model = SentenceTransformer(MODEL_NAME)
    return model


def embed_texts(texts: list[str], batch_size: int = 64) -> np.ndarray:
    """Batch-embed texts into an (n, EMBED_DIM) float32 array of unit vectors.

    Normalized embeddings mean cosine similarity == dot product, which is what
    Qdrant is configured for (Distance.COSINE).
    """
    if not texts:
        return np.empty((0, EMBED_DIM), dtype=np.float32)

    model = get_model()
    vectors = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    return vectors.astype(np.float32)
