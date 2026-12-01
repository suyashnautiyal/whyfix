# whyfix

LLM-powered agent that reads open-source issues across GitHub and surfaces the ones you'd actually want to fix — each with a plain-English reason why.

Paste a resume, get back five issues from real repos with a one-line "why you" per pick.

## How it works
1. **Ingest** — pull open issues from a curated list of ~50 OSS repos via the GitHub API, store in Postgres.
2. **Embed** — each issue (`title + body`) goes through OpenAI `text-embedding-3-small`, stored in `pgvector`.
3. **Retrieve** — on request, embed the resume, pull the top-25 nearest issues by cosine similarity.
4. **Rerank** — `gpt-4o-mini` picks the final top-K with a structured `why` string for each.

## Repo layout
- `web/` — Next.js 15 + TypeScript + Tailwind. One page: paste resume, see matches.
- `api/` — Python 3.11 + FastAPI. Endpoints, ingestion script, Dockerfile.

## Local run (one command per terminal)

Backend:
```bash
cd api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in DATABASE_URL, OPENAI_API_KEY, GITHUB_TOKEN
# apply api/schema.sql in the Supabase SQL editor
python -m api.ingest --limit 5  # dry run
python -m api.ingest            # full
uvicorn app.main:app --reload
```

Frontend:
```bash
cd web
cp .env.local.example .env.local  # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev
```

Open http://localhost:3000.

## Deploy
- Backend: any container host (Render, Fly, Railway) — `api/Dockerfile` is ready.
- Frontend: Vercel, `web/` as the project root.
- Database: Supabase (free tier handles ~2k embedded issues comfortably).
