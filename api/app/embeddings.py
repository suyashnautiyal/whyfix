import time

from google import genai
from google.genai import types
from google.genai.errors import ClientError

from .config import settings

_client = genai.Client(api_key=settings.gemini_api_key)

# Truncate each text to ~1500 chars (~400 tokens) before embedding.
# The title + opening of the body carries the semantic signal;
# stack traces and boilerplate at the end don't help retrieval.
MAX_CHARS = 1500


def _prep(text: str) -> str:
    return text.replace("\n", " ").strip()[:MAX_CHARS]


def _embed_one_batch(cleaned: list[str], max_retries: int = 8, base_wait: int = 30) -> list[list[float]]:
    for attempt in range(max_retries):
        try:
            resp = _client.models.embed_content(
                model=settings.embedding_model,
                contents=cleaned,
                config=types.EmbedContentConfig(
                    output_dimensionality=settings.embedding_dim,
                ),
            )
            return [list(e.values) for e in resp.embeddings]
        except ClientError as e:
            code = getattr(e, "code", None)
            if code == 429 and attempt < max_retries - 1:
                wait = base_wait * (attempt + 1)
                print(f"    rate limited, sleeping {wait}s (attempt {attempt+1}/{max_retries})")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError("unreachable")


def embed(text: str) -> list[float]:
    # Called on every user request: fail fast (max ~3s of waiting) instead of
    # the ingestion-style 8 retries with 30-210s sleeps, which outlast any
    # HTTP timeout. Ingestion still uses embed_batch with the long backoff.
    return _embed_one_batch([_prep(text)], max_retries=2, base_wait=3)[0]


def embed_batch(texts: list[str], sub_batch_size: int = 5) -> list[list[float]]:
    cleaned = [_prep(t) for t in texts]
    results: list[list[float]] = []
    for i in range(0, len(cleaned), sub_batch_size):
        chunk = cleaned[i : i + sub_batch_size]
        results.extend(_embed_one_batch(chunk))
        if i + sub_batch_size < len(cleaned):
            time.sleep(4)
    return results