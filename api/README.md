# whyfix API

Python FastAPI backend for whyfix — handles GitHub issue ingestion, embeddings, and LLM-based reranking.

## Stack
- FastAPI + Pydantic
- Postgres (Supabase) with `pgvector` for semantic search
- OpenAI `text-embedding-3-small` for embeddings, `gpt-4o-mini` for reranking

## Endpoints
- `GET /health` — status + indexed issue count
- `POST /match` — body `{ "resume": "...", "k": 5 }` → top-K issues with per-match `why`

## Local setup
```bash
cd api
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in DATABASE_URL, OPENAI_API_KEY, GITHUB_TOKEN
```

Apply schema in Supabase SQL editor — open `schema.sql`, paste into the Supabase SQL editor, and run.

Populate the index (one-time, ~5 min for ~2k issues):
```bash
python -m api.ingest --limit 10   # dry run with 10 repos first
python -m api.ingest              # full ingest
```

Run the API:
```bash
uvicorn app.main:app --reload
# → http://localhost:8000/docs
```

## Deploy
Any container host that runs the included `Dockerfile` — Render, Fly, Railway. Set the same env vars. Expose port 8000.
