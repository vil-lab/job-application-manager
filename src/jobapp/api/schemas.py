"""Pydantic request and response models for the local HTTP API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from jobapp.domain.schemas import (
    AchievementDoc,
    ContactDoc,
    EducationDoc,
    GenerationOptions,
    LanguageDoc,
    ParsedPosting,
    PreferencesDoc,
    ProfileDoc,
    ReferenceDoc,
    SkillDoc,
)


class ApiModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class ProviderOut(ApiModel):
    key: str
    label: str
    is_local: bool
    description: str


class MetaOut(ApiModel):
    demo: bool
    providers: list[ProviderOut]
    provider: str
    privacy_label: str
    data_folder: str
    database: str
    exports: str


class StaleApplicationOut(ApiModel):
    id: int
    company: str
    job_title: str
    idle_days: int


class DashboardOut(ApiModel):
    total: int
    counts_by_status: dict[str, int]
    per_week: list[tuple[str, int]]
    ever_applied: int
    responded: int
    interviews: int
    rejections: int
    response_rate: float | None
    rejection_rate: float | None
    weeks: int
    reminder_days: int
    profile_problems: list[str]
    stale: list[StaleApplicationOut]


class ApplicationInputIn(ApiModel):
    company: str = Field(min_length=1)
    job_title: str = Field(min_length=1)
    url: str | None = None
    location: str | None = None
    date_found: date | None = None
    date_applied: date | None = None
    deadline: date | None = None
    salary_expectation: str | None = None
    contact_person: str | None = None
    contact_email: str | None = None
    notes: str | None = None


class RequirementOut(ApiModel):
    id: int
    kind: Literal["required", "nice_to_have"]
    text: str
    sort_order: int


class PostingOut(ApiModel):
    raw_text: str
    normalized_text: str
    title: str | None
    company: str | None
    location: str | None
    requirements: list[str]
    nice_to_haves: list[str]
    tech_stack: list[str]
    application_instructions: str | None
    no_cover_letter: bool
    language: str | None
    method: str
    model: str | None
    requirement_rows: list[RequirementOut]


class StatusHistoryOut(ApiModel):
    id: int
    from_status: str | None
    to_status: str
    changed_at: datetime
    note: str | None


class ApplicationOut(ApiModel):
    id: int
    company: str
    job_title: str
    url: str | None
    location: str | None
    date_found: date | None
    date_applied: date | None
    deadline: date | None
    salary_expectation: str | None
    contact_person: str | None
    contact_email: str | None
    notes: str | None
    status: str
    status_changed_at: datetime
    last_follow_up_at: datetime | None
    created_at: datetime
    updated_at: datetime
    posting: PostingOut | None
    status_history: list[StatusHistoryOut]
    stale: bool
    idle_days: int


class ApplicationListItemOut(ApiModel):
    id: int
    company: str
    job_title: str
    status: str
    location: str | None
    date_found: date | None
    date_applied: date | None
    deadline: date | None
    stale: bool
    idle_days: int


class DuplicateOut(ApiModel):
    id: int
    company: str
    job_title: str
    status: str


class CreateApplicationIn(ApiModel):
    application: ApplicationInputIn
    posting: ParsedPosting | None = None
    raw_posting: str | None = None
    normalized_posting: str | None = None
    allow_duplicate: bool = False


class ChangeStatusIn(ApiModel):
    status: str
    note: str | None = None
    reopen: bool = False


class ExtractPostingIn(ApiModel):
    text: str = Field(min_length=1)
    cloud_confirmed: bool = False


class ExtractPostingOut(ApiModel):
    parsed: ParsedPosting
    normalized_text: str


class AchievementOut(AchievementDoc):
    id: int


class ExperienceOut(ApiModel):
    id: int
    company: str
    role: str
    location: str | None = None
    start: str | None = None
    end: str | None = None
    employment_type: str | None = None
    description: str | None = None
    achievements: list[AchievementOut] = Field(default_factory=list)


class ProjectOut(ApiModel):
    id: int
    name: str
    description: str | None = None
    url: str | None = None
    start: str | None = None
    end: str | None = None
    achievements: list[AchievementOut] = Field(default_factory=list)


class SkillOut(SkillDoc):
    id: int


class EducationOut(EducationDoc):
    id: int


class LanguageOut(LanguageDoc):
    id: int


class ReferenceOut(ReferenceDoc):
    id: int


class ProfileOut(ApiModel):
    contact: ContactDoc
    summary: str | None = None
    preferences: PreferencesDoc = Field(default_factory=PreferencesDoc)
    experience: list[ExperienceOut] = Field(default_factory=list)
    projects: list[ProjectOut] = Field(default_factory=list)
    achievements: list[AchievementOut] = Field(default_factory=list)
    skills: list[SkillOut] = Field(default_factory=list)
    education: list[EducationOut] = Field(default_factory=list)
    languages: list[LanguageOut] = Field(default_factory=list)
    references: list[ReferenceOut] = Field(default_factory=list)


class ContactIn(ApiModel):
    contact: ContactDoc
    summary: str | None = None


class AchievementIn(ApiModel):
    achievement: AchievementDoc
    experience_id: int | None = None
    project_id: int | None = None


class ProfileYamlIn(ApiModel):
    text: str


class ProfileYamlOut(ApiModel):
    text: str


class SettingsOut(ApiModel):
    provider: str
    reminder_days: int
    anthropic_model: str | None
    gemini_model: str | None
    ollama_model: str | None
    cloud_consent_at: str | None
    providers: list[ProviderOut]
    effective_models: dict[str, str | None]


class SettingsIn(ApiModel):
    provider: str
    reminder_days: int = Field(ge=1, le=365)
    anthropic_model: str | None = None
    gemini_model: str | None = None
    ollama_model: str | None = None
    cloud_consent_confirmed: bool = False


class ProviderCheckIn(ApiModel):
    anthropic_model: str | None = None
    gemini_model: str | None = None
    ollama_model: str | None = None


class AvailabilityOut(ApiModel):
    ok: bool
    message: str


class BackupOut(ApiModel):
    path: str | None


class GapItemOut(ApiModel):
    id: int
    requirement_text: str
    kind: str
    coverage: str
    evidence_fact_ids: list[str]
    note: str | None


class LetterVersionOut(ApiModel):
    id: int
    version_no: int
    origin: str
    mode: str
    body_text: str
    tone: str | None
    length: str | None
    language: str | None
    provider: str | None
    model: str | None
    is_cloud: bool
    prompt_version: str | None
    fact_ids_used: list[str]
    validation_status: str
    validation_issues: list[dict[str, str]]
    warnings_acknowledged: bool
    is_final: bool
    created_at: datetime
    gap_items: list[GapItemOut]


class LettersOut(ApiModel):
    defaults: GenerationOptions
    profile_problems: list[str]
    no_cover_letter: bool
    has_posting: bool
    provider: ProviderOut
    fact_text: dict[str, str]
    versions: list[LetterVersionOut]


class GenerateLetterIn(ApiModel):
    options: GenerationOptions
    use_template: bool = False
    cloud_confirmed: bool = False


class GenerateLetterOut(ApiModel):
    version: LetterVersionOut
    notes: list[str]


class EditLetterIn(ApiModel):
    body: str = Field(min_length=1)


class FinalizeLetterIn(ApiModel):
    acknowledge: bool = False


class ExportLetterIn(ApiModel):
    body_unchanged: bool = False
    placeholders_confirmed: bool = False


class ProfileImportResult(ApiModel):
    profile: ProfileDoc
