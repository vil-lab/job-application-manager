"""Build the configured provider. "template" means no language model at all."""

from __future__ import annotations

from dataclasses import dataclass

from jobapp.config import Settings
from jobapp.llm.anthropic_provider import AnthropicProvider
from jobapp.llm.base import LLMProvider
from jobapp.llm.gemini_provider import GeminiProvider
from jobapp.llm.ollama_provider import OllamaProvider
from jobapp.services.settings_service import AppSettings


@dataclass(frozen=True)
class ProviderInfo:
    key: str
    label: str
    is_local: bool
    description: str


PROVIDERS: dict[str, ProviderInfo] = {
    "template": ProviderInfo(
        "template",
        "Template (no AI)",
        True,
        "Deterministic letter built from your profile. Fully offline, always grounded.",
    ),
    "ollama": ProviderInfo(
        "ollama",
        "Ollama (local model)",
        True,
        "Runs a model on this machine. Nothing leaves your computer.",
    ),
    "anthropic": ProviderInfo(
        "anthropic",
        "Anthropic Claude (cloud)",
        False,
        "Sends the posting and selected profile facts to Anthropic's API.",
    ),
    "gemini": ProviderInfo(
        "gemini",
        "Google Gemini (cloud)",
        False,
        "Sends the posting and selected profile facts to Google's Gemini API.",
    ),
}


def model_for(key: str, settings: Settings, app: AppSettings) -> str | None:
    if key == "anthropic":
        return app.anthropic_model or settings.anthropic_model
    if key == "gemini":
        return app.gemini_model or settings.gemini_model
    if key == "ollama":
        return app.ollama_model or settings.ollama_model
    return None


def build_provider(key: str, settings: Settings, app: AppSettings) -> LLMProvider | None:
    model = model_for(key, settings, app)
    timeout = settings.llm_timeout_seconds
    if key == "template":
        return None
    if key == "anthropic":
        api_key = (
            settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
        )
        return AnthropicProvider(api_key, model or settings.anthropic_model, timeout=timeout)
    if key == "gemini":
        api_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
        return GeminiProvider(api_key, model or settings.gemini_model, timeout=timeout)
    if key == "ollama":
        return OllamaProvider(
            settings.ollama_host,
            model or settings.ollama_model,
            num_ctx=settings.ollama_num_ctx,
            timeout=timeout,
        )
    raise ValueError(f"Unknown provider {key!r}")


def provider_status(key: str, settings: Settings, app: AppSettings) -> tuple[bool, str]:
    provider = build_provider(key, settings, app)
    if provider is None:
        return True, "No language model needed."
    return provider.check_available()
