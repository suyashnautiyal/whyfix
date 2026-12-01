"""Pull open issues from curated repos, embed them, and store in Postgres.

Usage:
    python -m api.ingest            # uses REPOS constant below
    python -m api.ingest --limit 10 # cap repos for a quick dry run
"""
from __future__ import annotations

import argparse
import time
from typing import Iterable

import httpx

from api.app.config import settings
from api.app.db import connection, pool
from api.app.embeddings import embed_batch

REPOS: list[str] = [
    "facebook/react",
    "vercel/next.js",
    "tailwindlabs/tailwindcss",
    "vitejs/vite",
    "remix-run/remix",
    "shadcn-ui/ui",
    "TanStack/query",
    "pmndrs/zustand",
    "reduxjs/redux-toolkit",
    "nestjs/nest",
    "expressjs/express",
    "fastapi/fastapi",
    "pydantic/pydantic",
    "encode/httpx",
    "tiangolo/sqlmodel",
    "langchain-ai/langchain",
    "langchain-ai/langgraph",
    "run-llama/llama_index",
    "chroma-core/chroma",
    "qdrant/qdrant",
    "pgvector/pgvector",
    "supabase/supabase",
    "prisma/prisma",
    "drizzle-team/drizzle-orm",
    "trpc/trpc",
    "colinhacks/zod",
    "withastro/astro",
    "nuxt/nuxt",
    "sveltejs/kit",
    "solidjs/solid",
    "qwikifier/qwik",
    "vuejs/core",
    "mui/material-ui",
    "chakra-ui/chakra-ui",
    "radix-ui/primitives",
    "framer/motion",
    "preactjs/preact",
    "sidorares/node-mysql2",
    "mongodb/node-mongodb-native",
    "redis/node-redis",
    "nodejs/node",
    "oven-sh/bun",
    "denoland/deno",
    "microsoft/TypeScript",
    "eslint/eslint",
    "prettier/prettier",
    "vitest-dev/vitest",
    "jestjs/jest",
    "cypress-io/cypress",
    "playwright-community/playwright",
]

API = "https://api.github.com"
PAGE_SIZE = 50
ISSUES_PER_REPO = 40
BATCH_EMBED = 20


def github_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def fetch_repo(client: httpx.Client, slug: str) -> dict | None:
    r = client.get(f"{API}/repos/{slug}", headers=github_headers(), timeout=20)
    if r.status_code != 200:
        print(f"  skip repo {slug}: HTTP {r.status_code}")
        return None
    return r.json()


def fetch_issues(client: httpx.Client, slug: str) -> list[dict]:
    issues: list[dict] = []
    page = 1
    while len(issues) < ISSUES_PER_REPO:
        r = client.get(
            f"{API}/repos/{slug}/issues",
            headers=github_headers(),
            params={"state": "open", "per_page": PAGE_SIZE, "page": page},
            timeout=20,
        )
        if r.status_code != 200:
            print(f"  issues HTTP {r.status_code} on {slug}")
            break
        batch = r.json()
        if not batch:
            break
        for item in batch:
            if "pull_request" in item:
                continue
            issues.append(item)
            if len(issues) >= ISSUES_PER_REPO:
                break
        page += 1
        if len(batch) < PAGE_SIZE:
            break
    return issues


def upsert_repo(conn, slug: str, repo: dict) -> int:
    owner, name = slug.split("/", 1)
    row = conn.execute(
        """
        insert into repos (id, owner, name, stars, topics)
        values (%s, %s, %s, %s, %s)
        on conflict (id) do update set
          stars = excluded.stars, topics = excluded.topics, fetched_at = now()
        returning id
        """,
        (
            repo["id"],
            owner,
            name,
            repo.get("stargazers_count", 0),
            repo.get("topics", []) or [],
        ),
    ).fetchone()
    return row[0]


def upsert_issues(conn, repo_id: int, raw: list[dict]) -> list[tuple[int, str]]:
    """Returns [(issue_id, text_for_embedding)] for freshly inserted/updated rows."""
    pending: list[tuple[int, str]] = []
    for item in raw:
        text = f"{item['title']}\n\n{item.get('body') or ''}"
        conn.execute(
            """
            insert into issues (id, repo_id, number, title, body, url, labels, state, created_at, updated_at)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (id) do update set
              title = excluded.title,
              body = excluded.body,
              labels = excluded.labels,
              state = excluded.state,
              updated_at = excluded.updated_at
            """,
            (
                item["id"],
                repo_id,
                item["number"],
                item["title"],
                item.get("body") or "",
                item["html_url"],
                [l["name"] for l in item.get("labels", [])],
                item["state"],
                item["created_at"],
                item["updated_at"],
            ),
        )
        pending.append((item["id"], text))
    return pending


def embed_pending(conn, pending: list[tuple[int, str]]) -> int:
    """Only embed rows whose embedding is missing or stale."""
    if not pending:
        return 0
    ids = [p[0] for p in pending]
    rows = conn.execute(
        "select id from issues where id = any(%s) and embedding is null",
        (ids,),
    ).fetchall()
    missing = {r[0] for r in rows}
    todo = [(iid, txt) for iid, txt in pending if iid in missing]
    if not todo:
        return 0

    written = 0
    for i in range(0, len(todo), BATCH_EMBED):
        chunk = todo[i : i + BATCH_EMBED]
        vectors = embed_batch([t for _, t in chunk])
        for (iid, _), vec in zip(chunk, vectors):
            conn.execute(
                "update issues set embedding = %s, embedded_at = now() where id = %s",
                (vec, iid),
            )
            written += 1
    return written


def run(repos: Iterable[str]) -> None:
    pool.open()
    try:
        with httpx.Client() as client:
            for slug in repos:
                print(f"→ {slug}")
                repo = fetch_repo(client, slug)
                if not repo:
                    continue
                issues = fetch_issues(client, slug)
                if not issues:
                    print("  no open issues")
                    continue
                with connection() as conn:
                    repo_id = upsert_repo(conn, slug, repo)
                    pending = upsert_issues(conn, repo_id, issues)
                    added = embed_pending(conn, pending)
                print(f"  {len(issues)} issues, embedded {added} new")
                time.sleep(0.3)
    finally:
        pool.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    repos = REPOS[: args.limit] if args.limit else REPOS
    run(repos)


if __name__ == "__main__":
    main()
