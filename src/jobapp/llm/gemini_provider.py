"""Google Gemini (cloud). JSON mode with the schema in the prompt."""

from __future__ import annotations

import time
from typing import Any

from jobapp.llm.base import (
    LLMError,
    LLMResponseError,
    LLMUnavailableError,
    parse_json_object,
    schema_instruction,
)

_TRANSIENT = {429, 500, 502, 503, 504}


class GeminiProvider:
    name = "gemini"
    is_local = False

    def __init__(self, api_key: str | None, model: str, *, timeout: float = 120.0) -> None:
        self.model = model
        self._api_key = api_key
        self._timeout = timeout
        self._client: Any = None

    def check_available(self) -> tuple[bool, str]:
        if not self._api_key:
            return False, "GEMINI_API_KEY is not set (see .env.example)."
        return True, f"API key configured; model {self.model}."

    def _get_client(self) -> Any:
        if not self._api_key:
            raise LLMUnavailableError("GEMINI_API_KEY is not set (see .env.example).")
        if self._client is None:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(timeout=int(self._timeout * 1000)),
            )
        return self._client

    def generate_json(
        self, *, system: str, user: str, schema: dict[str, Any], max_tokens: int = 2048
    ) -> dict[str, Any]:
        from google.genai import errors, types

        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            max_output_tokens=max_tokens,
            temperature=0.2,
        )
        prompt = f"{user}\n\n{schema_instruction(schema)}"
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=self.model, contents=prompt, config=config
                )
                text = response.text or ""
                if not text.strip():
                    raise LLMResponseError("Gemini returned an empty response.")
                return parse_json_object(text)
            except errors.APIError as exc:
                code = getattr(exc, "code", None)
                if code in (401, 403):
                    raise LLMUnavailableError("Gemini rejected the API key.") from exc
                if code == 404:
                    raise LLMUnavailableError(f"Gemini model '{self.model}' not found.") from exc
                if code in _TRANSIENT and attempt < 2:
                    last_exc = exc
                    time.sleep(2**attempt)
                    continue
                raise LLMError(f"Gemini API error {code}: {exc}") from exc
            except (ConnectionError, TimeoutError, OSError) as exc:
                raise LLMUnavailableError(f"Could not reach Gemini: {exc}") from exc
        raise LLMError(f"Gemini failed after retries: {last_exc}")
