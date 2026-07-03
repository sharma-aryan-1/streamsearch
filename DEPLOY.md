# Deploying the live demo (Hugging Face Spaces, Docker SDK)

The demo tier is a self-contained Docker image: the search index is **baked in
at build time**, so the Space is never empty — even after Hugging Face restarts
its ephemeral storage. No external cloud services are required for this tier.

## Prerequisites

- A free [Hugging Face account](https://huggingface.co/join).
- `git` (and optionally the `huggingface_hub` CLI: `pip install huggingface_hub`).

## One-time setup

1. **Create a Space** at <https://huggingface.co/new-space>:
   - **SDK:** Docker → *Blank*.
   - **Hardware:** CPU basic (free) is enough (~2 vCPU / 16 GB).
   - Name it e.g. `streamsearch`.

2. **Push this repo to the Space.** The Space is a git remote:

   ```bash
   git remote add space https://huggingface.co/spaces/<your-username>/streamsearch
   git push space main
   ```

   > The `README.md` YAML frontmatter (`sdk: docker`, `app_port: 7860`) tells the
   > Space how to run the image. The `Dockerfile` at the repo root builds it:
   > installs deps, runs `scripts/build_index.py` to bake the index, warms the
   > embedding model, then launches FastAPI (internal :8000) + Streamlit (:7860).

3. **Wait for the build** (first build ~5–10 min: it installs torch and embeds
   3,000 abstracts). When it finishes, the public URL is live:
   `https://huggingface.co/spaces/<your-username>/streamsearch`.

4. **Put that URL at the top of the README** (replace the "deploy with DEPLOY.md"
   placeholder) and on your resume.

## Verifying

- The **Search** tab returns ranked results over the arXiv sample corpus.
- The **Ingest a document** tab accepts pasted text; searching a phrase from it
  then surfaces it — proving live indexing.
- Restart the Space (Settings → Factory reboot): it comes back **non-empty**
  because the index is baked into the image.

## Optional: back the demo with managed cloud services (Option B)

To make the live ingest genuinely traverse Qdrant Cloud instead of the embedded
store, set these as **Space secrets** (Settings → Variables and secrets):

| Secret | Where to get it |
|---|---|
| `QDRANT_URL` | [Qdrant Cloud](https://cloud.qdrant.io) free 1 GB cluster |
| `QDRANT_API_KEY` | Qdrant Cloud cluster API key |

With `QDRANT_URL` set, `build_index.py` and the app target the cloud collection
instead of the baked on-disk one. (Astra Cassandra + Kafka wiring lands in
Phases 2–3.)

## Local equivalent

```bash
python scripts/build_index.py
python app/dev.py          # UI http://localhost:8501, API http://localhost:8000
```
