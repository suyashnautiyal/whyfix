import hashlib
import json
import re
import time
from collections import OrderedDict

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

# --- Tuning knobs -----------------------------------------------------------
RETRIEVE_N = 25        # vector search still looks at 25 issues (free)
RERANK_N = 12          # but only the best 12 are sent to the LLM
RESUME_CHARS = 1500    # was 4000; first 1500 chars hold most skills
BODY_CHARS = 200       # was 600 per issue
CACHE_SIZE = 200

RERANK_SYSTEM = """You match a resume to open-source issues. Pick the top-K issues the candidate could realistically fix.
Prefer: close skill fit, well-defined issues, different repos. Skip issues needing skills the resume does not show.
For each pick write one sentence: "<specific skill from resume>, which directly applies to <specific requirement in the issue>."
Return JSON only: {"matches":[{"id":<id>,"why":"<sentence>"}]}. Return exactly K picks, ranked best first (fewer only if there are fewer than K candidates). Never invent ids."""

# model name -> unix time until which we skip it (set after a 429)
_cooldown: dict[str, float] = {}
# resume hash -> (matches, considered)
_cache: "OrderedDict[str, tuple[list[IssueMatch], int]]" = OrderedDict()


def _payload(resume: str, candidates: list[dict], k: int) -> str:
    slim = [
        {"id": c["id"], "repo": c["repo"], "title": c["title"],
         "labels": c["labels"], "body": c["body"][:BODY_CHARS]}
        for c in candidates[:RERANK_N]
    ]
    # separators=(",", ":") drops the spaces json.dumps adds by default
    return json.dumps({"resume": resume[:RESUME_CHARS], "k": k, "candidates": slim},
                      ensure_ascii=False, separators=(",", ":"))


def _set_cooldown(model: str, err: Exception) -> None:
    # A per-day quota won't reset in 30 seconds, so park the model much longer.
    msg = str(err)
    seconds = 6 * 3600 if "PerDay" in msg or "per_day" in msg.lower() else 60
    _cooldown[model] = time.time() + seconds
    print(f"    {model} rate limited -> cooling down {seconds}s")


def _try_rerank(payload: str):
    """Return the LLM response, or None if every model is unavailable.
    Never sleeps on a 429: it moves straight to the next model."""
    for model in _MODEL_CHAIN:
        if _cooldown.get(model, 0) > time.time():
            continue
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
            usage = getattr(resp, "usage_metadata", None)
            if usage:
                print(f"    rerank ok with {model}: in={usage.prompt_token_count} "
                      f"out={usage.candidates_token_count}")
            return resp
        except ClientError as e:
            code = getattr(e, "code", None)
            if code == 429:
                _set_cooldown(model, e)
            elif code in (400, 404):
                _cooldown[model] = time.time() + 24 * 3600  # retired model
            else:
                print(f"    {model} client error {code}")
        except ServerError as e:
            _cooldown[model] = time.time() + 30
            print(f"    {model} server error {e.code}, skipping for 30s")
    return None


_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9.+#-]{1,}")
_SKILLS = {
    "python", "fastapi", "django", "flask", "sql", "postgresql", "postgres", "pgvector",
    "sqlalchemy", "pydantic", "javascript", "typescript", "react", "next.js", "nextjs",
    "node.js", "nodejs", "express", "mongodb", "docker", "redis", "api", "rest",
    "embeddings", "llm", "rag", "nlp", "langchain", "langgraph", "tailwind", "css",
    "testing", "pytest", "async", "graphql", "kubernetes", "aws", "go", "rust", "java",
}


def _template_why(resume_words: set[str], c: dict) -> str:
    issue_words = {w.lower() for w in _WORD.findall(
        f"{c['title']} {' '.join(c['labels'])} {c['body'][:800]}")}
    shared = sorted((resume_words & issue_words) & _SKILLS)
    if shared:
        return f"Your experience with {', '.join(shared[:2])} lines up with what this issue needs."
    return "Closely matches the skills and projects in your resume."


def _fallback(resume: str, candidates: list[dict], k: int) -> list[IssueMatch]:
    """No LLM available: return the top vector matches, one per repo where possible."""
    resume_words = {w.lower() for w in _WORD.findall(resume)}
    picked, seen_repos = [], set()
    for c in candidates:
        if c["repo"] in seen_repos:
            continue
        picked.append(c)
        seen_repos.add(c["repo"])
        if len(picked) == k:
            break
    for c in candidates:  # top up if there weren't enough distinct repos
        if len(picked) == k:
            break
        if c not in picked:
            picked.append(c)
    return [IssueMatch(repo=c["repo"], title=c["title"], url=c["url"],
                       labels=c["labels"], why=_template_why(resume_words, c))
            for c in picked]


def match(resume: str, k: int = 5) -> tuple[list[IssueMatch], int]:
    key = hashlib.sha256(f"{k}:{resume.strip()}".encode()).hexdigest()
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]

    query_vec = embed(resume)

    with connection() as conn:
        # HNSW finds ~ef_search nearest rows *before* the WHERE filter runs;
        # the default (40) can leave only a handful of open issues.
        conn.execute("SET hnsw.ef_search = 200")
        rows = conn.execute(
            """
            select i.id, r.owner, r.name, i.title, i.url, i.labels, i.body
            from issues i
            join repos r on r.id = i.repo_id
            where i.state = 'open'
              and i.embedding is not null
              and i.title not ilike '%%dependency dashboard%%'
            order by i.embedding <=> %s::vector
            limit %s
            """,
            (query_vec, RETRIEVE_N),
        ).fetchall()

    candidates = [
        {"id": r[0], "repo": f"{r[1]}/{r[2]}", "title": r[3], "url": r[4],
         "labels": r[5] or [], "body": r[6] or ""}
        for r in rows
    ]
    if not candidates:
        return [], 0

    matches: list[IssueMatch] = []
    resp = _try_rerank(_payload(resume, candidates, k))
    if resp is not None:
        try:
            picks = json.loads(resp.text).get("matches", [])
        except (json.JSONDecodeError, AttributeError):
            picks = []
        by_id = {c["id"]: c for c in candidates}
        for p in picks[:k]:
            c = by_id.get(p.get("id"))
            if c:
                matches.append(IssueMatch(repo=c["repo"], title=c["title"], url=c["url"],
                                          labels=c["labels"], why=p.get("why", "").strip()))

    if not matches:
        matches = _fallback(resume, candidates, k)
    else:
        if len(matches) < k:
            # LLM returned too few picks: top up with the best remaining vector matches
            used = {m.url for m in matches}
            rest = [c for c in candidates if c["url"] not in used]
            matches += _fallback(resume, rest, k - len(matches))
        _cache[key] = (matches, len(candidates))  # only cache real LLM results
        if len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)

    return matches, len(candidates)