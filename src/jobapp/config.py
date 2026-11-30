"""Environment-level configuration (API keys, data dir, model defaults).

Runtime preferences that the user edits in the UI (selected provider, reminder
days, ...) live in the ``app_setting`` table instead; see
:mod:`jobapp.services.settings_service`.
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def _env_files() -> tuple[Path, ...]:
    """`.env` in the working directory, and next to the executable for the packaged app."""
    files = [Path(".env")]
    if getattr(sys, "frozen", False):
        files.insert(0, Path(sys.executable).resolve().parent / ".env")
    return tuple(files)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JOBAPP_",
        env_file=_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    data_dir: Path | None = None

    anthropic_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("ANTHROPIC_API_KEY", "JOBAPP_ANTHROPIC_API_KEY"),
    )
    gemini_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY", "JOBAPP_GEMINI_API_KEY"),
    )
    ollama_host: str = Field(
        default="http://localhost:11434",
        validation_alias=AliasChoices("OLLAMA_HOST", "JOBAPP_OLLAMA_HOST"),
    )

    anthropic_model: str = "claude-sonnet-5-5"
    gemini_model: str = "gemini-3.5-flash"
    ollama_model: str = "llama3.1:8b"
    ollama_num_ctx: int = 8192
    llm_timeout_seconds: float = 120.0


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
