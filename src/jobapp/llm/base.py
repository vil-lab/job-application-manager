"""The single interface every language-model provider implements."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol, runtime_checkable


class LLMError(RuntimeError):
    """Any provider failure. The message is shown to the user."""


class LLMUnavailableError(LLMError):
    """Provider not configured or not reachable (missing key, server down, model missing)."""


class LLMResponseError(LLMError):
    """The provider answered, but not with valid JSON for the requested schema."""


@runtime_checkable
class LLMProvider(Protocol):
    name: str
    model: str
    is_local: bool

    def generate_json(
        self, *, system: str, user: str, schema: dict[str, Any], max_tokens: int = 2048
    ) -> dict[str, Any]:
        """Return a JSON object that should match ``schema``."""
        ...

    def check_available(self) -> tuple[bool, str]:
        """Cheap readiness check: (ok, human-readable message)."""
        ...


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from a model reply, tolerating code fences and chatter."""
    cleaned = _FENCE_RE.sub("", text.strip())
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise LLMResponseError("The model did not return JSON.") from None
        try:
            value = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMResponseError(f"The model returned invalid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise LLMResponseError("The model returned JSON, but not an object.")
    return value


def schema_instruction(schema: dict[str, Any]) -> str:
    return (
        "Respond with ONE JSON object and nothing else. It must match this JSON Schema:\n"
        + json.dumps(schema, indent=1)
    )
