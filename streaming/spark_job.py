"""Spark Structured Streaming: Kafka -> embed -> Cassandra + Qdrant.

Reads the `documents` topic, and in a foreachBatch handler:
  1. parses the JSON micro-batch into Documents,
  2. batch-embeds them ONCE (using the shared embed.py — never a per-row UDF),
  3. writes raw docs + metadata to Cassandra (plain cassandra-driver),
  4. upserts the vectors to Qdrant.

Delivery is at-least-once (checkpointed micro-batches); we do not implement
exactly-once. Cassandra and Qdrant upserts are idempotent on document id, so
replays are harmless.
"""

from __future__ import annotations

import json
import logging
import os
import sys

# Make src/ importable (baked at /app/src in the image).
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from pyspark.sql import SparkSession

from streamsearch import config
from streamsearch.embed import embed_texts
from streamsearch.schema import (
    Document, KAFKA_TOPIC, QDRANT_COLLECTION, EMBED_DIM,
    CASSANDRA_KEYSPACE, CREATE_KEYSPACE_CQL, CREATE_TABLE_CQL, INSERT_CQL,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("spark_job")

# Pin the exact connector coordinate for Spark 3.5.1 / Scala 2.12. A mismatch
# here is the single biggest time sink; keep this in lockstep with pyspark.
KAFKA_CONNECTOR = "org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.1"
CHECKPOINT = os.getenv("CHECKPOINT_LOCATION", "/tmp/checkpoints/documents")

# Lazily-created driver-side singletons (never per row, never per batch).
_cassandra = {"session": None, "insert": None}
_qdrant = None


def get_cassandra():
    if _cassandra["session"] is None:
        from cassandra.cluster import Cluster

        cluster = Cluster([config.CASSANDRA_HOST], port=config.CASSANDRA_PORT)
        session = cluster.connect()
        session.execute(CREATE_KEYSPACE_CQL)
        session.execute(CREATE_TABLE_CQL)
        session.set_keyspace(CASSANDRA_KEYSPACE)
        _cassandra["session"] = session
        _cassandra["insert"] = session.prepare(INSERT_CQL)
        log.info("Cassandra ready at %s:%s", config.CASSANDRA_HOST, config.CASSANDRA_PORT)
    return _cassandra["session"], _cassandra["insert"]


def get_qdrant():
    global _qdrant
    if _qdrant is None:
        from qdrant_client import QdrantClient
        from qdrant_client.http import models as qmodels

        _qdrant = QdrantClient(url=config.QDRANT_URL)
        existing = {c.name for c in _qdrant.get_collections().collections}
        if QDRANT_COLLECTION not in existing:
            _qdrant.create_collection(
                collection_name=QDRANT_COLLECTION,
                vectors_config=qmodels.VectorParams(
                    size=EMBED_DIM, distance=qmodels.Distance.COSINE),
            )
        log.info("Qdrant ready at %s", config.QDRANT_URL)
    return _qdrant


def _qdrant_point_id(doc_id: str) -> int:
    import hashlib

    return int(hashlib.md5(doc_id.encode()).hexdigest()[:15], 16)


def process_batch(batch_df, epoch_id: int) -> None:
    rows = batch_df.collect()  # micro-batch to the driver
    if not rows:
        return

    docs = [Document.from_json(json.loads(r["json"])) for r in rows]
    vectors = embed_texts([d.embed_input for d in docs])  # ONE embed call

    # --- Cassandra: metadata + raw text ---
    from cassandra.concurrent import execute_concurrent_with_args
    from qdrant_client.http import models as qmodels

    session, insert = get_cassandra()
    execute_concurrent_with_args(
        session, insert,
        [(d.id, d.title, d.text, d.source) for d in docs],
        concurrency=32,
    )

    # --- Qdrant: vectors ---
    client = get_qdrant()
    points = [
        qmodels.PointStruct(
            id=_qdrant_point_id(d.id),
            vector=vectors[i].tolist(),
            payload={"doc_id": d.id, "title": d.title, "text": d.text,
                     "source": d.source},
        )
        for i, d in enumerate(docs)
    ]
    client.upsert(collection_name=QDRANT_COLLECTION, points=points)

    log.info("Batch %d: wrote %d docs to Cassandra + Qdrant", epoch_id, len(docs))


def main() -> None:
    available_now = os.getenv("AVAILABLE_NOW", "true").lower() == "true"

    spark = (
        SparkSession.builder
        .appName("StreamSearch")
        .config("spark.jars.packages", KAFKA_CONNECTOR)
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    stream = (
        spark.readStream
        .format("kafka")
        .option("kafka.bootstrap.servers", config.KAFKA_BOOTSTRAP)
        .option("subscribe", KAFKA_TOPIC)
        .option("startingOffsets", "earliest")
        .load()
        .selectExpr("CAST(value AS STRING) AS json")
    )

    writer = (
        stream.writeStream
        .foreachBatch(process_batch)
        .option("checkpointLocation", CHECKPOINT)
    )
    # AvailableNow drains the current backlog then stops (clean proof runs);
    # otherwise run continuously in ~5s micro-batches.
    query = (writer.trigger(availableNow=True) if available_now
             else writer.trigger(processingTime="5 seconds")).start()

    log.info("Streaming started (available_now=%s). Reading topic %r.",
             available_now, KAFKA_TOPIC)
    query.awaitTermination()
    log.info("Stream finished.")


if __name__ == "__main__":
    main()
