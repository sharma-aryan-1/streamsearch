import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "producer"))

from streamsearch.schema import Document
from produce import serialize, load_corpus


def test_serialize_roundtrips_document():
    doc = Document(id="d1", title="A title", text="some body text", source="test")
    key, value = serialize(doc)
    assert key == b"d1"
    parsed = json.loads(value.decode("utf-8"))
    assert Document.from_json(parsed) == doc


def test_serialize_handles_unicode():
    doc = Document(id="u1", title="Ünïçødé", text="naïve café résumé", source="test")
    _, value = serialize(doc)
    parsed = json.loads(value.decode("utf-8"))
    assert parsed["title"] == "Ünïçødé"
    assert parsed["text"] == "naïve café résumé"


def test_load_corpus_respects_limit(tmp_path):
    p = tmp_path / "c.jsonl"
    rows = [{"id": str(i), "title": f"t{i}", "text": f"body {i}"} for i in range(10)]
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    docs = list(load_corpus(p, limit=3))
    assert len(docs) == 3
    assert docs[0].id == "0"
