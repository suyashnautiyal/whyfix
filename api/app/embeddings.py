from openai import OpenAI

from .config import settings

_client = OpenAI(api_key=settings.openai_api_key)


def embed(text: str) -> list[float]:
    text = text.replace("\n", " ").strip()
    resp = _client.embeddings.create(
        model=settings.embedding_model,
        input=text,
    )
    return resp.data[0].embedding


def embed_batch(texts: list[str]) -> list[list[float]]:
    cleaned = [t.replace("\n", " ").strip() for t in texts]
    resp = _client.embeddings.create(
        model=settings.embedding_model,
        input=cleaned,
    )
    return [item.embedding for item in resp.data]
