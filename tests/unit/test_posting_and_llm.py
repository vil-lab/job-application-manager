from __future__ import annotations

import pytest

from jobapp.domain.text import default_vocabulary, keywords
from jobapp.llm.base import LLMError, LLMResponseError, parse_json_object
from jobapp.llm.fake_provider import FakeProvider
from jobapp.posting.heuristic import detect_no_cover_letter, heuristic_parse
from jobapp.posting.normalize import MAX_POSTING_CHARS, normalize_posting, strip_html
from jobapp.posting.parser import parse_posting
from tests.conftest import posting_text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Python, FastAPI and Postgres on k8s", {"Python", "FastAPI", "PostgreSQL", "Kubernetes"}),
        ("RESTful APIs; we rest on weekends", {"REST"}),
        ("C++ and C# but not ASP.NETCore", {"C++", "C#"}),
        ("Spring Boot (and spring cleaning)", {"Spring"}),
        ("CI/CD with GitHub Actions", {"CI/CD", "GitHub Actions"}),
    ],
)
def test_tech_vocabulary(text: str, expected: set[str]) -> None:
    assert default_vocabulary().find(text) == expected


def test_vocabulary_with_profile_aliases() -> None:
    vocab = default_vocabulary().with_extra([("Acme DSL", ["adsl"]), ("PostgreSQL", ["pgsql"])])
    assert vocab.find("We use adsl and pgsql") == {"Acme DSL", "PostgreSQL"}


def test_keywords_drop_stopwords_and_stem() -> None:
    assert keywords("Strong experience mentoring engineers") == {"mentor", "engineer"}


def test_parse_acme_posting() -> None:
    p = heuristic_parse(normalize_posting(posting_text("acme_senior_python.txt")).text)
    assert (p.title, p.company) == ("Senior Python Engineer", "Acme Freight")
    assert p.location == "Amsterdam, Netherlands (hybrid)"
    assert len(p.requirements) == 5 and p.requirements[0] == "5+ years of experience with Python"
    assert p.nice_to_haves == [
        "Experience with Apache Kafka",
        "Familiarity with Terraform",
        "Experience with Redis",
    ]
    assert {"Kubernetes", "Kafka", "Terraform"} <= set(p.tech_stack)
    assert p.application_instructions and "cover letter" in p.application_instructions
    assert not p.no_cover_letter


def test_parse_no_cover_letter_posting() -> None:
    p = heuristic_parse(normalize_posting(posting_text("globex_data_engineer_no_letter.txt")).text)
    assert (p.title, p.company, p.location) == ("Data Engineer", "Globex Retail", "Remote (EU)")
    assert p.no_cover_letter
    assert p.nice_to_haves == ["Experience with Spark", "Knowledge of German"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Please send your CV only.", True),
        ("A cover letter is not required.", True),
        ("Do not attach a cover letter", True),
        ("Bewerbung ohne Anschreiben", True),
        ("Send your CV and a cover letter.", False),
    ],
)
def test_no_cover_letter_detection(text: str, expected: bool) -> None:
    assert detect_no_cover_letter(text) is expected


def test_html_posting_is_cleaned_and_boilerplate_removed() -> None:
    raw = posting_text("umbrella_platform_html.txt")
    normalized = normalize_posting(raw)
    assert "<li>" not in normalized.text and "&amp;" not in normalized.text
    assert "equal opportunity" not in normalized.text.lower()
    assert normalized.removed_boilerplate == 1
    p = heuristic_parse(normalized.text)
    assert p.company == "Umbrella Cloud Services & Co"
    assert "Experience with Kubernetes in production" in p.requirements
    assert not any("Pension" in r for r in p.requirements)


def test_strip_html_keeps_plain_text() -> None:
    assert strip_html("Salary < 100k & bonus > 0") == "Salary < 100k & bonus > 0"


def test_non_english_posting_is_flagged() -> None:
    result = parse_posting(posting_text("initech_backend_de.txt"))
    assert result.parsed.language == "de"
    assert any("'de'" in w for w in result.parsed.warnings)
    assert result.parsed.requirements  # German headings are recognised


def test_long_posting_is_truncated_and_short_warned() -> None:
    long = normalize_posting("Requirements\n" + ("- Python experience\n" * 3000))
    assert long.truncated and len(long.text) <= MAX_POSTING_CHARS
    assert any("very short" in w for w in normalize_posting("Engineer wanted").warnings)


def test_llm_extraction_is_merged_and_validated() -> None:
    fake = FakeProvider(
        [
            {
                "title": "Senior Python Engineer",
                "company": "",
                "location": "Amsterdam",
                "requirements": ["Python", "k8s"],
                "nice_to_haves": [],
                "tech_stack": ["python", "k8s"],
                "application_instructions": "",
                "no_cover_letter": False,
            }
        ]
    )
    result = parse_posting(posting_text("acme_senior_python.txt"), fake)
    p = result.parsed
    assert p.method == "llm" and p.model == "fake:fake-1"
    assert p.company == "Acme Freight"  # filled from the heuristic parser
    assert p.requirements == ["Python", "k8s"]
    assert "Kubernetes" in p.tech_stack
    assert "untrusted" in fake.calls[0].system


def test_llm_failure_falls_back_to_heuristic() -> None:
    fake = FakeProvider([LLMError("Ollama is not running")])
    p = parse_posting(posting_text("acme_senior_python.txt"), fake).parsed
    assert p.method == "heuristic"
    assert p.warnings[0].startswith("AI extraction failed (Ollama is not running)")
    assert len(p.requirements) == 5


def test_llm_schema_mismatch_falls_back() -> None:
    fake = FakeProvider([{"requirements": "not a list"}])
    assert parse_posting(posting_text("acme_senior_python.txt"), fake).parsed.method == "heuristic"


@pytest.mark.parametrize(
    "text",
    ['{"a": 1}', '```json\n{"a": 1}\n```', 'Sure! Here you go: {"a": 1} Hope it helps.'],
)
def test_parse_json_object_tolerates_chatter(text: str) -> None:
    assert parse_json_object(text) == {"a": 1}


@pytest.mark.parametrize("text", ["no json", "[1, 2]", '{"a": '])
def test_parse_json_object_rejects_garbage(text: str) -> None:
    with pytest.raises(LLMResponseError):
        parse_json_object(text)
