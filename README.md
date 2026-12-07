# whyfix

[**Live Demo**](https://whyfix.vercel.app) | [GitHub Repo](https://github.com/suyashnautiyal/whyfix)

| Empty State | Matches Generated |
| :---: | :---: |
| ![Empty State](./demo-empty.png) | ![Results](./demo-results.png) |

LLM-powered agent that reads open-source issues across GitHub and surfaces the ones you'd actually want to fix — each with a plain-English reason why.

Paste a resume, get back five issues from real repos with a one-line "why you" per pick.

## Architecture
**Next.js (Frontend)** ➡️ **FastAPI (Backend)** ➡️ **Supabase Postgres + pgvector (Storage)** ➡️ **Gemini API (Embeddings & Reranking)**

## How it works
1. **Ingest** — pull open issues from ~50 OSS repos via GitHub API, store in Postgres.
2. **Embed** — each issue (`title + body`) goes through Gemini `gemini-embedding-001` (1536 dims), stored in `pgvector` with an HNSW index.
3. **Retrieve** — on request, embed the resume, pull the top-25 nearest issues by cosine similarity.
4. **Rerank** — Gemini `gemini-3.5-flash` picks the final top-K with a structured `why` string for each.

## Hard Problems Solved
- **Rate Limit Handling:** Free-tier embedding quotas enforce a 30K tokens/min limit. Issues are truncated to 1,500 chars and batched with exponential backoff to avoid `429 RESOURCE_EXHAUSTED` errors.
- **Model Deprecation Resilience:** Google frequently retires models. Implemented a fallback chain (`3.5-flash` ➡️ `3.5-flash-lite` ➡️ `3.1-flash-lite`) that catches `404` and `503` errors, ensuring the endpoint never crashes even during Google outages.
- **pgvector Type Casting:** Explicit `::vector` casting in SQLAlchemy/psycopg raw SQL to prevent `vector <=> double precision[]` operator mismatch errors.

## How I'd Evaluate This in Production
This is currently a demo, but a production system needs rigorous evaluation. If I were scaling this:
- **Retrieval (Recall@K):** Build a gold dataset of resumes mapped to hand-picked issues. Measure if the pgvector search actually retrieves the gold issue in the top-25 candidates. Low recall means bad embeddings or chunking.
- **Reranking (Contextual Precision):** Use an LLM-as-a-judge (via Ragas or DeepEval) to score if the final top-K picks are actually relevant.
- **Generation (Faithfulness):** Verify the `why` sentence doesn't hallucinate resume facts using an LLM judge. 

## Repo layout
- `web/` — Next.js 15 + TypeScript + Tailwind. One page: paste resume, see matches.
- `api/` — Python 3.11 + FastAPI. Endpoints, ingestion script, Dockerfile.

## Local run

**Backend:**
```bash
cd api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in DATABASE_URL, GEMINI_API_KEY, GITHUB_TOKEN
# apply api/schema.sql in the Supabase SQL editor
python -m api.ingest --limit 5  # dry run
python -m api.ingest            # full
uvicorn app.main:app --reload
```

**Frontend:**
```bash
cd web
cp .env.local.example .env.local  # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev
```

Open http://localhost:3000.

## Deploy
- Backend: Render (Python Web Service)
- Frontend: Vercel
- Database: Supabase (Postgres + pgvector)