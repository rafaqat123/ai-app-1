"""Settings, read from environment variables or the .env file."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["demo", "gemini", "groq", "ollama"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_provider: ProviderName = "demo"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "gemma4:e2b"
    # "none" skips the long hidden thinking step, which is very slow without a graphics card.
    ollama_reasoning_effort: Literal["none", "low", "medium", "high"] = "none"

    # Book search. The embedding model always runs locally.
    books_folder: str = "books"
    embedding_model: str = "bge-m3"
    search_min_score: float = 0.52  # set with: python -m evals.search
    # Free cloud services may keep what they receive, so book text stays here by default.
    send_book_text_to_cloud: bool = False

    # Local models can take minutes on a computer without a graphics card.
    llm_timeout_seconds: float = 1200
    database_url: str = "sqlite:///./unani.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
