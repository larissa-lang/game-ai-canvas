import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")
    llm_mode: str = os.getenv("LLM_MODE", "mock")
    llm_fixtures_path: str = os.getenv("LLM_FIXTURES_PATH", "fixtures/llm/demo.jsonl")
    llm_default_model: str = os.getenv("LLM_DEFAULT_MODEL", "mock-model")


settings = Settings()
