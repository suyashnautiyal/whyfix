from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        extra="ignore",
    )

    database_url: str
    github_token: str
    gemini_api_key: str
    openai_api_key: str = ""
    cors_origin: str = "http://localhost:3000"

    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 1536
    rerank_model: str = "gemini-3.5-flash-lite"


settings = Settings()