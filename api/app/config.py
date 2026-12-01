from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    openai_api_key: str
    github_token: str
    cors_origin: str = "http://localhost:3000"

    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536
    rerank_model: str = "gpt-4o-mini"


settings = Settings()
