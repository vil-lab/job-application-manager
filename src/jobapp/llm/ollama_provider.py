"""Ollama (fully local). Uses JSON-schema constrained output."""

from __future__ import annotations

from typing import Any

from jobapp.llm.base import (
    LLMError,
    LLMResponseError,
    LLMUnavailableError,
    parse_json_object,
    schema_instruction,
)

CHARS_PER_TOKEN = 3.5


def estimate_tokens(text: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN) + 1


class OllamaProvider:
    name = "ollama"
    is_local = True

    def __init__(self, host: str, model: str, *, num_ctx: int = 8192, timeout: float = 120.0):
        self.model = model
        self.host = host
        self.num_ctx = num_ctx
        self._timeout = timeout
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None:
            import ollama

            self._client = ollama.Client(host=self.host, timeout=self._timeout)
        return self._client

    def _model_names(self) -> list[str]:
        listing = self._get_client().list()
        models = getattr(listing, "models", None) or listing.get("models", [])
        names = []
        for m in models:
            name = getattr(m, "model", None) or (m.get("model") if isinstance(m, dict) else None)
            if name:
                names.append(str(name))
        return names

    def check_available(self) -> tuple[bool, str]:
        try:
            names = self._model_names()
        except Exception as exc:
            return False, f"Ollama is not reachable at {self.host} ({type(exc).__name__})."
        wanted = self.model if ":" in self.model else f"{self.model}:latest"
        if self.model not in names and wanted not in names:
            return False, f"Model '{self.model}' is not pulled. Run: ollama pull {self.model}"
        return True, f"Ollama running at {self.host}; model {self.model}."

    def generate_json(
        self, *, system: str, user: str, schema: dict[str, Any], max_tokens: int = 2048
    ) -> dict[str, Any]:
        import httpx
        import ollama

        prompt = f"{user}\n\n{schema_instruction(schema)}"
        needed = estimate_tokens(system) + estimate_tokens(prompt) + max_tokens
        if needed > self.num_ctx:
            raise LLMError(
                f"The prompt needs about {needed} tokens but the local context window is "
                f"{self.num_ctx}. Increase JOBAPP_OLLAMA_NUM_CTX or shorten the posting."
            )
        try:
            response = self._get_client().chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                format=schema,
                options={"temperature": 0.2, "num_ctx": self.num_ctx, "num_predict": max_tokens},
            )
        except ollama.ResponseError as exc:
            if exc.status_code == 404:
                raise LLMUnavailableError(
                    f"Model '{self.model}' is not pulled. Run: ollama pull {self.model}"
                ) from exc
            raise LLMError(f"Ollama error: {exc.error}") from exc
        except (httpx.ConnectError, ConnectionError) as exc:
            raise LLMUnavailableError(
                f"Ollama is not running at {self.host}. Start it with `ollama serve`."
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMError("Ollama timed out. Try a smaller model or a shorter posting.") from exc
        message = getattr(response, "message", None)
        content = getattr(message, "content", None)
        if content is None and isinstance(response, dict):
            content = response.get("message", {}).get("content")
        if not content:
            raise LLMResponseError("Ollama returned an empty response.")
        return parse_json_object(str(content))
