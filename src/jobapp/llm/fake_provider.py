"""Scripted provider for tests and offline demos. Never touches the network."""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from jobapp.llm.base import LLMError

Responder = Callable[[str, str, dict[str, Any]], dict[str, Any]]
Scripted = dict[str, Any] | Exception | Responder


@dataclass
class FakeCall:
    system: str
    user: str
    schema: dict[str, Any]


@dataclass
class FakeProvider:
    responses: list[Scripted] = field(default_factory=list)
    name: str = "fake"
    model: str = "fake-1"
    is_local: bool = True
    calls: list[FakeCall] = field(default_factory=list)

    def check_available(self) -> tuple[bool, str]:
        return True, "fake provider"

    def generate_json(
        self, *, system: str, user: str, schema: dict[str, Any], max_tokens: int = 2048
    ) -> dict[str, Any]:
        self.calls.append(FakeCall(system, user, schema))
        if not self.responses:
            raise LLMError("FakeProvider has no scripted response left.")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return item(system, user, schema)
        return copy.deepcopy(item)
