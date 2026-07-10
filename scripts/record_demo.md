# Proof-tier recording — shot list

A ~90-second screen recording that shows the real streaming pipeline end to end,
then the live demo site. Keep it tight; recruiters skim.

## Before you hit record

- Free the RAM: close other apps. Have Docker Desktop running.
- Reset for a clean run so counts start at zero:
  ```bash
  docker compose down -v          # wipe volumes (fresh Cassandra/Qdrant/topic)
  docker compose up -d            # redpanda + cassandra + qdrant
  ```
  Wait until `docker compose ps` shows cassandra **healthy** (~60 s).
- Have four terminals (or panes) ready in the repo, venv activated.
- Optional: increase terminal font size for legibility.

## Recording tools

- Windows: **Xbox Game Bar** (Win+G) or **OBS Studio** (free). OBS gives the
  cleanest output and lets you crop to the terminal + browser.
- Export as MP4, 1080p, < 30 MB if you plan to commit it; otherwise upload
  unlisted to YouTube and embed the link (see below).

## The shots

1. **Architecture (5 s).** Show the README architecture diagram or the app's
   "Architecture" tab. One sentence of voiceover/caption:
   "Documents stream through Kafka, Spark embeds them, they land in Cassandra
   and Qdrant."

2. **Start streaming (20 s).** Split screen:
   - Terminal A — produce into Kafka:
     ```bash
     python producer/produce.py --limit 300 --rate 100
     ```
   - Terminal B — run the Spark job; let the log line land on camera:
     ```bash
     docker compose --profile stream up spark-job
     ```
     Point at: `INFO Batch 0: wrote 300 docs to Cassandra + Qdrant`.

3. **Prove both stores populated (15 s).**
   ```bash
   docker exec streamsearch-cassandra cqlsh -e \
     "SELECT count(*) FROM streamsearch.documents;"
   curl -s http://localhost:6533/collections/documents | jq .result.points_count
   ```
   Show 300 in each.

4. **Query the streamed index with the same search stack (20 s).**
   ```bash
   python scripts/query_proof.py "support vector machine kernels"
   ```
   Point at a result whose `dense_rank` and `bm25_rank` differ (e.g. dense 10 /
   bm25 2) to show hybrid fusion doing real work.

5. **The live demo site (25 s).** Open the HF Space
   (https://huggingface.co/spaces/sharmaaryan/streamsearch):
   - run a search, show ranked results with scores;
   - paste a document into the **Ingest** box, submit, then search a phrase from
     it and show it appear in results within seconds.

6. **End card (5 s).** Show the live URL on screen.

## After recording

- If committing the file: put it at `docs/demo.mp4` and reference it in the
  README (`![demo](docs/demo.mp4)` renders as a link on GitHub; GitHub also
  auto-embeds an uploaded MP4 in a release/issue you can link to).
- If hosting (YouTube/Loom): set `VIDEO_URL` and the Streamlit UI shows it in
  the Architecture tab; put the same link at the top of the README.
