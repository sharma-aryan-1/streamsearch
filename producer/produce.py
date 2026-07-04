"""Stream the sample corpus into the Kafka topic as JSON events.

Reads data/corpus_sample.jsonl and produces one message per document, keyed by
document id, at a configurable rate. This is the entry point of the proof-tier
pipeline: producer -> Kafka -> Spark -> Cassandra + Qdrant.

Usage:
    python producer/produce.py --rate 50            # 50 msgs/sec
    python producer/produce.py --limit 500          # only first 500 docs
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

# Make src/ importable when run as a script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from streamsearch import config
from streamsearch.schema import Document, KAFKA_TOPIC

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("producer")


def serialize(doc: Document) -> tuple[bytes, bytes]:
    """Document -> (key, value) message bytes. Pure; unit-tested without a broker."""
    key = doc.id.encode("utf-8")
    value = json.dumps(doc.to_json(), ensure_ascii=False).encode("utf-8")
    return key, value


def load_corpus(path: Path, limit: int | None = None):
    with path.open(encoding="utf-8") as f:
        for i, line in enumerate(f):
            if limit is not None and i >= limit:
                break
            line = line.strip()
            if line:
                yield Document.from_json(json.loads(line))


def ensure_topic(bootstrap: str, topic: str, partitions: int = 1) -> None:
    """Create the topic if it does not exist (idempotent)."""
    from confluent_kafka.admin import AdminClient, NewTopic

    admin = AdminClient({"bootstrap.servers": bootstrap})
    existing = admin.list_topics(timeout=10).topics
    if topic in existing:
        log.info("Topic %r already exists", topic)
        return
    fs = admin.create_topics([NewTopic(topic, num_partitions=partitions,
                                       replication_factor=1)])
    for t, fut in fs.items():
        fut.result()  # raises on failure
        log.info("Created topic %r", t)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bootstrap", default=config.KAFKA_BOOTSTRAP)
    ap.add_argument("--topic", default=KAFKA_TOPIC)
    ap.add_argument("--corpus", type=Path, default=config.CORPUS_PATH)
    ap.add_argument("--rate", type=float, default=50.0, help="messages per second")
    ap.add_argument("--limit", type=int, default=None, help="max documents to send")
    args = ap.parse_args()

    from confluent_kafka import Producer

    ensure_topic(args.bootstrap, args.topic)
    producer = Producer({"bootstrap.servers": args.bootstrap,
                         "linger.ms": 50, "enable.idempotence": True})

    interval = 1.0 / args.rate if args.rate > 0 else 0.0
    sent = 0

    def _report(err, msg):
        if err is not None:
            log.error("Delivery failed for %s: %s", msg.key(), err)

    for doc in load_corpus(args.corpus, args.limit):
        key, value = serialize(doc)
        producer.produce(args.topic, key=key, value=value, on_delivery=_report)
        producer.poll(0)
        sent += 1
        if sent % 200 == 0:
            log.info("Produced %d messages", sent)
        if interval:
            time.sleep(interval)

    producer.flush()
    log.info("Done. Produced %d messages to topic %r", sent, args.topic)


if __name__ == "__main__":
    main()
