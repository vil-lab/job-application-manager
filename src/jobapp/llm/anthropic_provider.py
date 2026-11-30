"""Anthropic (cloud). Structured output via a forced tool call."""

from __future__ import annotations

from typing import Any

from jobapp.llm.base import LLMError, LLMResponseError, LLMUnavailableError


class AnthropicProvider:
    name = "anthropic"
    is_local = False

    def __init__(self, api_key: str | None, model: str, *, timeout: float = 120.0) -> None:
        self.model = model
        self._api_key = api_key
        self._timeout = timeout
        self._client: Any = None

    def check_available(self) -> tuple[bool, str]:
        if not self._api_key:
            return False, "ANTHROPIC_API_KEY is not set (see .env.example)."
        return True, f"API key configured; model {self.model}."

    def _get_client(self) -> Any:
        if not self._api_key:
            raise LLMUnavailableError("ANTHROPIC_API_KEY is not set (see .env.example).")
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(
                api_key=self._api_key, timeout=self._timeout, max_retries=2
            )
        return self._client

    def generate_json(
        self, *, system: str, user: str, schema: dict[str, Any], max_tokens: int = 2048
    ) -> dict[str, Any]:
        import anthropic

        client = self._get_client()
        try:
            response = client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                tools=[
                    {
                        "name": "submit",
                        "description": "Submit the result as structured data.",
                        "input_schema": schema,
                    }
                ],
                tool_choice={"type": "tool", "name": "submit"},
            )
        except anthropic.AuthenticationError as exc:
            raise LLMUnavailableError("Anthropic rejected the API key.") from exc
        except anthropic.NotFoundError as exc:
            raise LLMUnavailableError(f"Anthropic model '{self.model}' was not found.") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMUnavailableError(f"Could not reach Anthropic: {exc}") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("Anthropic rate limit reached. Try again in a minute.") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc

        for block in response.content:
            if getattr(block, "type", None) == "tool_use":
                data = block.input
                if isinstance(data, dict):
                    return data
        raise LLMResponseError("Anthropic did not return structured output.")
