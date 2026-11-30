from __future__ import annotations

from datetime import date
from typing import Any, ClassVar

import pytest

from jobapp.config import Settings
from jobapp.domain.schemas import Coverage, ProfileDoc, Requirement
from jobapp.generation.fact_pack import build_facts, total_experience_years
from jobapp.generation.selection import select
from jobapp.llm.base import LLMError, LLMUnavailableError
from jobapp.llm.ollama_provider import OllamaProvider
from jobapp.llm.registry import build_provider, provider_status
from jobapp.services.profile_service import parse_profile_yaml
from jobapp.services.settings_service import AppSettings

TODAY = date(2026, 11, 25)


@pytest.fixture
def doc(example_yaml: str) -> ProfileDoc:
    return parse_profile_yaml(example_yaml)


def req(text: str, i: int = 1, kind: str = "required") -> Requirement:
    return Requirement(req_id=f"R{i}", kind=kind, text=text)  # type: ignore[arg-type]


def test_total_years_merges_overlaps(doc: ProfileDoc) -> None:
    assert total_experience_years(doc, TODAY) == 8  # 2018-06 .. 2026-11


@pytest.mark.parametrize(
    ("text", "coverage"),
    [
        ("Experience with FastAPI or Django", Coverage.MET),
        ("Experience running services on Kubernetes", Coverage.NOT_COVERED),
        ("Python and Kubernetes", Coverage.PARTIAL),
        ("10+ years of experience with Python", Coverage.PARTIAL),
        ("Mentor other engineers", Coverage.MET),
        ("Knowledge of German", Coverage.NOT_COVERED),
    ],
)
def test_deterministic_coverage(doc: ProfileDoc, text: str, coverage: Coverage) -> None:
    sel = select(build_facts(doc, TODAY), [req(text)], today=TODAY)
    assert sel.matches[0].coverage == coverage


def test_selection_prefers_relevant_achievements(doc: ProfileDoc) -> None:
    sel = select(
        build_facts(doc, TODAY),
        [req("Experience with Airflow ETL pipelines"), req("Strong pandas skills", 2)],
        length="short",
        today=TODAY,
    )
    first_two = [sel.pack.by_id[a].raw for a in sel.achievement_ids[:2]]
    assert any("Airflow" in t for t in first_two)
    assert any("pandas" in t for t in first_two)
    assert len(sel.achievement_ids) == 4


def test_fact_ids_are_stable_and_inactive_skipped(doc: ProfileDoc) -> None:
    ids = build_facts(doc, TODAY).ids
    assert ids[:3] == ["M1", "E1", "A1"]
    doc.experience[0].achievements[0].active = False
    texts = [f.text for f in build_facts(doc, TODAY).facts]
    assert not any("p95 latency" in t for t in texts)


def test_registry_builds_providers_without_network() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    app = AppSettings()
    assert build_provider("template", settings, app) is None
    for key in ("anthropic", "gemini", "ollama"):
        provider = build_provider(key, settings, app)
        assert provider is not None and provider.name == key
    assert build_provider("anthropic", settings, AppSettings(anthropic_model="m")).model == "m"  # type: ignore[union-attr]
    ok, message = provider_status("anthropic", settings, app)
    assert not ok and "ANTHROPIC_API_KEY" in message


def test_cloud_provider_without_key_raises_unavailable() -> None:
    provider = build_provider("gemini", Settings(_env_file=None), AppSettings())  # type: ignore[call-arg]
    assert provider is not None
    with pytest.raises(LLMUnavailableError):
        provider.generate_json(system="s", user="u", schema={})


def test_ollama_context_window_guard() -> None:
    provider = OllamaProvider("http://127.0.0.1:1", "tiny", num_ctx=100)
    with pytest.raises(LLMError, match="context window"):
        provider.generate_json(system="x" * 1000, user="y", schema={}, max_tokens=50)


def test_ollama_unreachable_reports_clearly() -> None:
    provider = OllamaProvider("http://127.0.0.1:9", "llama3.1:8b", timeout=2)
    ok, message = provider.check_available()
    assert not ok and "not reachable" in message


def test_ollama_parses_chat_response() -> None:
    class Msg:
        content = '{"ok": true}'

    class Resp:
        message = Msg()

    class Client:
        def chat(self, **kwargs: Any) -> Resp:
            assert kwargs["options"]["num_ctx"] == 8192
            assert kwargs["format"] == {"type": "object"}
            return Resp()

    provider = OllamaProvider("http://x", "m")
    provider._client = Client()
    assert provider.generate_json(system="s", user="u", schema={"type": "object"}) == {"ok": True}


def test_anthropic_uses_forced_tool_call() -> None:
    from jobapp.llm.anthropic_provider import AnthropicProvider

    class Block:
        type = "tool_use"
        input: ClassVar[dict[str, int]] = {"ok": 1}

    class Messages:
        def create(self, **kwargs: Any) -> Any:
            assert kwargs["tool_choice"] == {"type": "tool", "name": "submit"}
            assert kwargs["tools"][0]["input_schema"] == {"type": "object"}
            return type("R", (), {"content": [Block()]})()

    provider = AnthropicProvider("key", "claude-test")
    provider._client = type("C", (), {"messages": Messages()})()
    assert provider.generate_json(system="s", user="u", schema={"type": "object"}) == {"ok": 1}
