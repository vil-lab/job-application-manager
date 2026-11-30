"""Structured posting extraction with a language model."""

from __future__ import annotations

import re
from typing import Any

from jinja2 import Environment, PackageLoader, StrictUndefined
from pydantic import BaseModel, Field, ValidationError

from jobapp.domain.schemas import ParsedPosting
from jobapp.llm.base import LLMProvider, LLMResponseError

PROMPT_VERSION = "extract_v1"

_env = Environment(
    loader=PackageLoader("jobapp.generation", "prompts"),
    undefined=StrictUndefined,
    autoescape=False,
    keep_trailing_newline=True,
)

EXTRACT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Job title, empty if unknown"},
        "company": {"type": "string", "description": "Hiring company, empty if unknown"},
        "location": {"type": "string", "description": "Location / remote policy, or empty"},
        "requirements": {"type": "array", "items": {"type": "string"}},
        "nice_to_haves": {"type": "array", "items": {"type": "string"}},
        "tech_stack": {"type": "array", "items": {"type": "string"}},
        "application_instructions": {"type": "string"},
        "no_cover_letter": {"type": "boolean"},
    },
    "required": [
        "title",
        "company",
        "location",
        "requirements",
        "nice_to_haves",
        "tech_stack",
        "application_instructions",
        "no_cover_letter",
    ],
}


class _Extracted(BaseModel):
    title: str | None = None
    company: str | None = None
    location: str | None = None
    requirements: list[str] = Field(default_factory=list)
    nice_to_haves: list[str] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)
    application_instructions: str | None = None
    no_cover_letter: bool = False


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def llm_extract(text: str, provider: LLMProvider) -> ParsedPosting:
    system = _env.get_template("extract_system_v1.j2").render()
    safe = re.sub(r"</?\s*job_posting\s*>", "[removed tag]", text, flags=re.IGNORECASE)
    user = _env.get_template("extract_user_v1.j2").render(posting=safe)
    raw = provider.generate_json(system=system, user=user, schema=EXTRACT_SCHEMA, max_tokens=1500)
    try:
        data = _Extracted.model_validate(raw)
    except ValidationError as exc:
        raise LLMResponseError(f"Extraction output did not match the schema: {exc}") from exc
    return ParsedPosting(
        title=_blank_to_none(data.title),
        company=_blank_to_none(data.company),
        location=_blank_to_none(data.location),
        requirements=[r.strip() for r in data.requirements if r.strip()][:25],
        nice_to_haves=[r.strip() for r in data.nice_to_haves if r.strip()][:15],
        tech_stack=[t.strip() for t in data.tech_stack if t.strip()][:40],
        application_instructions=_blank_to_none(data.application_instructions),
        no_cover_letter=data.no_cover_letter,
        method="llm",
        model=f"{provider.name}:{provider.model}",
    )
