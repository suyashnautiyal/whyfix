import json

from openai import OpenAI

from .config import settings
from .db import connection
from .embeddings import embed
from .schemas import IssueMatch

_client = OpenAI(api_key=settings.openai_api_key)

RERANK_SYSTEM = """You are the matching brain of whyfix. You read a candidate's resume and a list of open-source issues retrieved by semantic similarity, then pick the top-K issues the candidate would actually want to fix.

Rules for picking:
- Prefer issues where the candidate's demonstrated skills closely fit the fix scope.
- Prefer issues that are well-defined (clear reproduction or ask), not vague.
- Spread picks across different repos when quality is similar — avoid stacking one repo.
- Reject issues that require background the resume does not show.

For each pick, write a single-sentence `why` in plain English, addressing the candidate directly ("You've shipped X, and this needs X."). No fluff, no hedging. Be concrete about which resume signal matched which part of the issue.

Return STRICT JSON only, matching this shape:
{"matches": [{"id": <candidate id>, "why": "<one sentence>"}]}

Pick at most K items. If fewer than K are strong matches, return fewer. Never invent issue ids."""


def _candidate_blob(resume: str, candidates: list[dict], k: int) -> str:
    return json.dumps(
        {"resume": resume[:4000], "k": k, "candidates": candidates},
        ensure_ascii=False,
    )


def match(resume: str, k: int = 5) -> tuple[list[IssueMatch], int]:
    query_vec = embed(resume)

    with connection() as conn:
        rows = conn.execute(
            """
            select i.id, r.owner, r.name, i.title, i.url, i.labels, i.body
            from issues i
            join repos r on r.id = i.repo_id
            where i.state = 'open' and i.embedding is not null
            order by i.embedding <=> %s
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

    resp = _client.chat.completions.create(
        model=settings.rerank_model,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": RERANK_SYSTEM},
            {"role": "user", "content": _candidate_blob(resume, candidates, k)},
        ],
    )

    picks = json.loads(resp.choices[0].message.content).get("matches", [])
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
