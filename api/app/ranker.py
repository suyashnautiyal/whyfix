import json
import time

from google import genai
from google.genai import types
from google.genai.errors import ClientError, ServerError

from .config import settings
from .db import connection
from .embeddings import embed
from .schemas import IssueMatch

_client = genai.Client(api_key=settings.gemini_api_key)

_MODEL_CHAIN = [
    settings.rerank_model,
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash",
    
]

RERANK_SYSTEM = """You are the matching brain of whyfix. You read a candidate's resume and a list of open-source issues retrieved by semantic similarity, then pick the top-K issues the candidate would actually want to fix.

Rules for picking:
- Prefer issues where the candidate's demonstrated skills closely fit the fix scope.
- Prefer issues that are well-defined (clear reproduction or ask), not vague.
- Spread picks across different repos when quality is similar — avoid stacking one repo.
- Reject issues that require background the resume does not show.

For each pick, write a single-sentence `why` in plain English.
Do NOT start with "You've built..." or "You have experience in...".
Format: "<Specific skill from resume>, which directly applies to <specific technical requirement in the issue>."
Example: "Your experience building FastAPI backends for complex data extraction directly applies to fixing this OpenAPI codegen bug."

Return STRICT JSON only, matching this shape:
{"matches": [{"id": <candidate id>, "why": "<one sentence>"}]}

Pick at most K items. If fewer than K are strong matches, return fewer. Never invent issue ids."""


def _candidate_blob(resume: str, candidates: list[dict], k: int) -> str:
    return json.dumps(
        {"resume": resume[:4000], "k": k, "candidates": candidates},
        ensure_ascii=False,
    )


def _generate_with_fallback(payload: str):
    last_error = None
    for model in _MODEL_CHAIN:
        for attempt in range(3):
            try:
                resp = _client.models.generate_content(
                    model=model,
                    contents=payload,
                    config=types.GenerateContentConfig(
                        system_instruction=RERANK_SYSTEM,
                        temperature=0.2,
                        response_mime_type="application/json",
                    ),
                )
                print(f"    rerank succeeded with {model}")
                return resp
            except ClientError as e:
                code = getattr(e, "code", None)
                if code in (400, 404):
                    print(f"    {model} unavailable (code {code}), trying next")
                    last_error = e
                    break
                if code == 429 and attempt < 2:
                    wait = 30 * (attempt + 1)
                    print(f"    {model} rate limited, wait {wait}s")
                    time.sleep(wait)
                    last_error = e
                    continue
                raise
            except ServerError as e:
                if attempt < 2:
                    wait = 2 ** attempt
                    print(f"    {model} server error {e.code}, retry in {wait}s")
                    time.sleep(wait)
                    last_error = e
                    continue
                print(f"    {model} still failing, trying next")
                last_error = e
                break
    raise RuntimeError(f"all rerank models failed. last error: {last_error}")


def match(resume: str, k: int = 5) -> tuple[list[IssueMatch], int]:
    query_vec = embed(resume)

    with connection() as conn:
        rows = conn.execute(
            """
            select i.id, r.owner, r.name, i.title, i.url, i.labels, i.body
            from issues i
            join repos r on r.id = i.repo_id
            where i.state = 'open' and i.embedding is not null
            order by i.embedding <=> %s::vector
            limit 25
            """,
            (query_vec,),
        ).fetchall()

    candidates = [
        {
            "id": row[0],
            "repo": f"{row[1]}/{row[2]}",
            "title": row[3],
            "url": row[4],
            "labels": row[5],
            "body_excerpt": (row[6] or "")[:600],
        }
        for row in rows
    ]

    if not candidates:
        return [], 0

    resp = _generate_with_fallback(_candidate_blob(resume, candidates, k))

    picks = json.loads(resp.text).get("matches", [])
    by_id = {c["id"]: c for c in candidates}
    matches: list[IssueMatch] = []
    for p in picks[:k]:
        c = by_id.get(p.get("id"))
        if not c:
            continue
        matches.append(
            IssueMatch(
                repo=c["repo"],
                title=c["title"],
                url=c["url"],
                labels=c["labels"],
                why=p.get("why", "").strip(),
            )
        )

    return matches, len(candidates)