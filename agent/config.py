"""Settings from the environment (.env). Nothing here is hard-coded."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    llm_model: str
    llm_max_tokens: int
    database_url: str


def require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set. Run with `uv run --env-file .env ...`.")
    return value


def load_settings() -> Settings:
    return Settings(
        llm_base_url=require("LLM_BASE_URL"),
        llm_model=require("LLM_MODEL"),
        # Thinking mode is on: the budget must cover reasoning tokens as well as the answer.
        llm_max_tokens=int(os.environ.get("LLM_MAX_TOKENS", "4096")),
        database_url=require("DATABASE_URL"),
    )
