"""Shared record schema and store definitions.

One record shape flows through the whole system: the producer emits it as JSON
onto Kafka, Spark parses it, Cassandra stores the metadata, and Qdrant stores the
embedding keyed by the same id. Keeping the contract here means the demo tier and
proof tier cannot drift apart.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

# Embedding model config. all-MiniLM-L6-v2 is 384-dim, ~90 MB, chosen so the
# free demo host does not run out of memory (see spec, non-negotiable #2).
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBED_DIM = 384

# Qdrant collection holding the dense vectors.
QDRANT_COLLECTION = "documents"

# Kafka topic the producer streams onto and Spark consumes from.
KAFKA_TOPIC = "documents"


@dataclass
class Document:
    """A single corpus document. `id` is the join key across Kafka/Cassandra/Qdrant."""

    id: str
    title: str
    text: str
    source: str = "corpus_sample"

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, obj: dict[str, Any]) -> "Document":
        return cls(
            id=str(obj["id"]),
            title=obj.get("title", ""),
            text=obj["text"],
            source=obj.get("source", "corpus_sample"),
        )

    @property
    def embed_input(self) -> str:
        """Text fed to the embedder: title + body so titles carry weight."""
        return f"{self.title}\n\n{self.text}".strip() if self.title else self.text


# --- Cassandra ---------------------------------------------------------------
# Single-node keyspace/table for document metadata. The vector lives in Qdrant;
# Cassandra is the system of record for the raw text + metadata.
CASSANDRA_KEYSPACE = "streamsearch"
CASSANDRA_TABLE = "documents"

CREATE_KEYSPACE_CQL = (
    f"CREATE KEYSPACE IF NOT EXISTS {CASSANDRA_KEYSPACE} "
    "WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 1};"
)

CREATE_TABLE_CQL = f"""
CREATE TABLE IF NOT EXISTS {CASSANDRA_KEYSPACE}.{CASSANDRA_TABLE} (
    id text PRIMARY KEY,
    title text,
    text text,
    source text,
    ingested_at timestamp
);
"""

INSERT_CQL = f"""
INSERT INTO {CASSANDRA_KEYSPACE}.{CASSANDRA_TABLE} (id, title, text, source, ingested_at)
VALUES (?, ?, ?, ?, toTimestamp(now()));
"""
