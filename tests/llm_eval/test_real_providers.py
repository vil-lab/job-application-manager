"""Manual evaluation against real providers (never in CI).

Run with:  uv run pytest -m llm tests/llm_eval -s
Uses only the fictional example profile and postings. Cloud providers receive that fictional
data; configure keys in .env first. Ollama must be running for the local case.
"""

from __future__ import annotations

import pytest

from jobapp.config import Settings
from jobapp.domain.schemas import GenerationOptions, label_requirements
from jobapp.generation.pipeline import JobContext, generate_letter
from jobapp.llm.registry import build_provider
from jobapp.posting.parser import parse_posting
from jobapp.services.profile_service import parse_profile_yaml
from jobapp.services.settings_service import AppSettings
from tests.conftest import posting_text

pytestmark = pytest.mark.llm

POSTINGS = ["acme_senior_python.txt", "umbrella_platform_html.txt"]


@pytest.mark.parametrize("provider_key", ["ollama", "anthropic", "gemini"])
@pytest.mark.parametrize("posting_file", POSTINGS)
def test_real_provider_stays_grounded(
    provider_key: str, posting_file: str, example_yaml: str
) -> None:
    provider = build_provider(provider_key, Settings(), AppSettings())
    assert provider is not None
    ok, message = provider.check_available()
    if not ok:
        pytest.skip(message)
    result = parse_posting(posting_text(posting_file), provider)
    p = result.parsed
    job = JobContext(
        p.title,
        p.company,
        result.normalized.text,
        label_requirements(p.requirements, p.nice_to_haves),
        p.tech_stack,
    )
    letter = generate_letter(parse_profile_yaml(example_yaml), job, GenerationOptions(), provider)
    print(
        f"\n--- {provider_key} / {posting_file}: {letter.report.status}, attempts={letter.attempts}"
    )
    print(letter.body_text)
    for issue in letter.report.issues:
        print(f"  [{issue.severity}] {issue.message}")
    assert letter.report.status != "failed"
