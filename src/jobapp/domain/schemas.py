"""Pydantic DTOs shared by the YAML import/export, parser and generator."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from jobapp.domain.timeutil import format_partial_date, normalize_partial_date


def _check_month(value: object) -> str | None:
    """Validate a profile date and store it as ISO 'YYYY[-MM[-DD]]'."""
    if value is None or value == "":
        return None
    text = str(value).strip()
    if text.lower() in {"present", "current", "now"}:
        return None
    return normalize_partial_date(text)


Month = str | None


class Tone(StrEnum):
    PROFESSIONAL = "professional"
    WARM = "warm"
    ENTHUSIASTIC = "enthusiastic"
    CONCISE = "concise"


class Length(StrEnum):
    SHORT = "short"
    STANDARD = "standard"


class GapHandling(StrEnum):
    HONEST_SENTENCE = "honest_sentence"
    PLACEHOLDER = "placeholder"
    OMIT = "omit"


class Mode(StrEnum):
    LETTER = "letter"
    MESSAGE = "message"


class Coverage(StrEnum):
    MET = "met"
    PARTIAL = "partial"
    NOT_COVERED = "not_covered"


class _Doc(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# --------------------------------------------------------------------------- profile YAML


class ContactDoc(_Doc):
    full_name: str = Field(min_length=1)
    headline: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    website: str | None = None
    linkedin: str | None = None
    github: str | None = None


class PreferencesDoc(_Doc):
    tone: Tone = Tone.PROFESSIONAL
    length: Length = Length.STANDARD
    language: str = "en"
    gap_handling: GapHandling = GapHandling.HONEST_SENTENCE
    signature: str | None = None


class AchievementDoc(_Doc):
    text: str = Field(min_length=3)
    metric: str | None = None
    metric_context: str | None = None
    tags: list[str] = Field(default_factory=list)
    active: bool = True

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, tags: list[str]) -> list[str]:
        seen: list[str] = []
        for tag in tags:
            norm = normalize_tag(tag)
            if norm and norm not in seen:
                seen.append(norm)
        return sorted(seen)


class ExperienceDoc(_Doc):
    company: str = Field(min_length=1)
    role: str = Field(min_length=1)
    location: str | None = None
    start: Month = None
    end: Month = None
    employment_type: str | None = None
    description: str | None = None
    achievements: list[AchievementDoc] = Field(default_factory=list)

    @field_validator("start", "end", mode="before")
    @classmethod
    def _months(cls, value: object) -> str | None:
        return _check_month(value)

    @model_validator(mode="after")
    def _start_required(self) -> ExperienceDoc:
        if not self.start:
            raise ValueError("start is required (DD/MM/YYYY)")
        # Compare at the coarser precision of the two, e.g. '2021-03' vs '2021-03-15'.
        n = min(len(self.start), len(self.end or ""))
        if self.end and self.end[:n] < self.start[:n]:
            raise ValueError(
                f"end {format_partial_date(self.end)} is before start "
                f"{format_partial_date(self.start)}"
            )
        return self


class ProjectDoc(_Doc):
    name: str = Field(min_length=1)
    description: str | None = None
    url: str | None = None
    start: Month = None
    end: Month = None
    achievements: list[AchievementDoc] = Field(default_factory=list)

    @field_validator("start", "end", mode="before")
    @classmethod
    def _months(cls, value: object) -> str | None:
        return _check_month(value)


class SkillDoc(_Doc):
    name: str = Field(min_length=1)
    category: str | None = None
    level: str | None = None
    years: float | None = Field(default=None, ge=0, le=60)
    aliases: list[str] = Field(default_factory=list)


class EducationDoc(_Doc):
    institution: str = Field(min_length=1)
    degree: str | None = None
    field: str | None = None
    start: Month = None
    end: Month = None
    notes: str | None = None

    @field_validator("start", "end", mode="before")
    @classmethod
    def _months(cls, value: object) -> str | None:
        return _check_month(value)


class LanguageDoc(_Doc):
    language: str = Field(min_length=1)
    proficiency: str | None = None


class ReferenceDoc(_Doc):
    """Someone who can vouch for you. Kept local: never part of letters or prompts."""

    name: str = Field(min_length=1)
    job_title: str | None = None
    company: str | None = None
    email: str | None = None
    phone: str | None = None
    relation: str | None = None

    def as_text(self) -> str:
        """Multi-line block for pasting into application forms."""
        title = ", ".join(x for x in (self.job_title, self.company) if x)
        lines = [self.name, title, self.email, self.phone]
        if self.relation:
            lines.append(f"Relationship: {self.relation}")
        return "\n".join(x for x in lines if x)


class ProfileDoc(_Doc):
    """The YAML document format (see examples/example_profile.yaml)."""

    version: Literal[1] = 1
    contact: ContactDoc
    summary: str | None = None
    preferences: PreferencesDoc = Field(default_factory=PreferencesDoc)
    experience: list[ExperienceDoc] = Field(default_factory=list)
    projects: list[ProjectDoc] = Field(default_factory=list)
    achievements: list[AchievementDoc] = Field(
        default_factory=list, description="Standalone achievements (not tied to a job or project)"
    )
    skills: list[SkillDoc] = Field(default_factory=list)
    education: list[EducationDoc] = Field(default_factory=list)
    languages: list[LanguageDoc] = Field(default_factory=list)
    references: list[ReferenceDoc] = Field(
        default_factory=list, description="Never used in letters or sent to a language model"
    )


def normalize_tag(tag: str) -> str:
    return re.sub(r"\s+", "-", tag.strip().lower())


# --------------------------------------------------------------------------- postings


class ParsedPosting(BaseModel):
    """Extracted posting fields; editable by the user before saving."""

    title: str | None = None
    company: str | None = None
    location: str | None = None
    requirements: list[str] = Field(default_factory=list)
    nice_to_haves: list[str] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)
    application_instructions: str | None = None
    no_cover_letter: bool = False
    language: str | None = None
    method: Literal["llm", "heuristic", "manual"] = "manual"
    model: str | None = None
    warnings: list[str] = Field(default_factory=list)


class Requirement(BaseModel):
    """A posting requirement with a stable prompt ID (R1.., N1..)."""

    req_id: str
    kind: Literal["required", "nice_to_have"]
    text: str
    db_id: int | None = None


def label_requirements(required: list[str], nice: list[str]) -> list[Requirement]:
    reqs = [
        Requirement(req_id=f"R{i}", kind="required", text=t)
        for i, t in enumerate(required, start=1)
        if t.strip()
    ]
    reqs += [
        Requirement(req_id=f"N{i}", kind="nice_to_have", text=t)
        for i, t in enumerate(nice, start=1)
        if t.strip()
    ]
    return reqs


# --------------------------------------------------------------------------- generation


class GenerationOptions(BaseModel):
    tone: Tone = Tone.PROFESSIONAL
    length: Length = Length.STANDARD
    language: str = "en"
    mode: Mode = Mode.LETTER
    gap_handling: GapHandling = GapHandling.HONEST_SENTENCE


class GapItem(BaseModel):
    req_id: str
    kind: Literal["required", "nice_to_have"]
    requirement_text: str
    coverage: Coverage
    fact_ids: list[str] = Field(default_factory=list)
    note: str | None = None
    requirement_db_id: int | None = None


class SentenceKind(StrEnum):
    CLAIM = "claim"
    GENERIC = "generic"
    GAP = "gap"
    PLACEHOLDER = "placeholder"


class Sentence(BaseModel):
    text: str
    kind: SentenceKind = SentenceKind.GENERIC
    fact_ids: list[str] = Field(default_factory=list)


class Paragraph(BaseModel):
    sentences: list[Sentence] = Field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(s.text.strip() for s in self.sentences if s.text.strip())
