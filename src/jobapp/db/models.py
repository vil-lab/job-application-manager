"""SQLAlchemy 2.0 ORM models. See README > Data model for the overview."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from jobapp.domain.status import ALL_STATUS_VALUES, INITIAL_STATUS
from jobapp.domain.timeutil import as_utc, utcnow

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class UTCDateTime(TypeDecorator[datetime]):
    """Stores naive UTC in SQLite, always returns timezone-aware UTC datetimes."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return as_utc(value).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return as_utc(value)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {  # noqa: RUF012
        dict[str, Any]: JSON,
        list[Any]: JSON,
        datetime: UTCDateTime,
    }


def _status_check() -> str:
    values = ", ".join(f"'{v}'" for v in ALL_STATUS_VALUES)
    return f"status IN ({values})"


# --------------------------------------------------------------------------- profile

achievement_tag = Table(
    "achievement_tag",
    Base.metadata,
    Column("achievement_id", ForeignKey("achievement.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True),
)


class Profile(Base):
    __tablename__ = "profile"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200))
    headline: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(60))
    location: Mapped[str | None] = mapped_column(String(200))
    website: Mapped[str | None] = mapped_column(String(300))
    linkedin: Mapped[str | None] = mapped_column(String(300))
    github: Mapped[str | None] = mapped_column(String(300))
    summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    preferences: Mapped[LetterPreferences | None] = relationship(
        back_populates="profile", cascade="all, delete-orphan", uselist=False
    )
    experiences: Mapped[list[WorkExperience]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="WorkExperience.sort_order",
    )
    projects: Mapped[list[Project]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", order_by="Project.sort_order"
    )
    achievements: Mapped[list[Achievement]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", order_by="Achievement.sort_order"
    )
    skills: Mapped[list[Skill]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", order_by="Skill.id"
    )
    education: Mapped[list[Education]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", order_by="Education.sort_order"
    )
    languages: Mapped[list[LanguageSkill]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", order_by="LanguageSkill.id"
    )
    references: Mapped[list[Reference]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", order_by="Reference.sort_order"
    )


class LetterPreferences(Base):
    __tablename__ = "letter_preferences"

    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), primary_key=True
    )
    default_tone: Mapped[str] = mapped_column(String(30), default="professional")
    default_length: Mapped[str] = mapped_column(String(20), default="standard")
    default_language: Mapped[str] = mapped_column(String(10), default="en")
    gap_handling: Mapped[str] = mapped_column(String(30), default="honest_sentence")
    signature: Mapped[str | None] = mapped_column(Text)

    profile: Mapped[Profile] = relationship(back_populates="preferences")


class WorkExperience(Base):
    __tablename__ = "work_experience"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), index=True
    )
    company: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(200))
    start_month: Mapped[str] = mapped_column(String(10))
    end_month: Mapped[str | None] = mapped_column(String(10))
    employment_type: Mapped[str | None] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(default=0)

    profile: Mapped[Profile] = relationship(back_populates="experiences")
    achievements: Mapped[list[Achievement]] = relationship(
        back_populates="experience", order_by="Achievement.sort_order", cascade="all"
    )


class Project(Base):
    __tablename__ = "project"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(String(300))
    start_month: Mapped[str | None] = mapped_column(String(10))
    end_month: Mapped[str | None] = mapped_column(String(10))
    sort_order: Mapped[int] = mapped_column(default=0)

    profile: Mapped[Profile] = relationship(back_populates="projects")
    achievements: Mapped[list[Achievement]] = relationship(
        back_populates="project", order_by="Achievement.sort_order", cascade="all"
    )


class Tag(Base):
    __tablename__ = "tag"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)


class Achievement(Base):
    __tablename__ = "achievement"
    __table_args__ = (
        CheckConstraint(
            "NOT (experience_id IS NOT NULL AND project_id IS NOT NULL)", name="single_parent"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), index=True
    )
    experience_id: Mapped[int | None] = mapped_column(
        ForeignKey("work_experience.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    metric_value: Mapped[str | None] = mapped_column(String(60))
    metric_context: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    profile: Mapped[Profile] = relationship(back_populates="achievements")
    experience: Mapped[WorkExperience | None] = relationship(back_populates="achievements")
    project: Mapped[Project | None] = relationship(back_populates="achievements")
    tags: Mapped[list[Tag]] = relationship(secondary=achievement_tag, order_by="Tag.name")

    @property
    def tag_names(self) -> list[str]:
        return [t.name for t in self.tags]


class Skill(Base):
    __tablename__ = "skill"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str | None] = mapped_column(String(30))
    level: Mapped[str | None] = mapped_column(String(30))
    years: Mapped[float | None] = mapped_column()

    profile: Mapped[Profile] = relationship(back_populates="skills")
    aliases: Mapped[list[SkillAlias]] = relationship(
        back_populates="skill", cascade="all, delete-orphan", order_by="SkillAlias.alias"
    )

    @property
    def alias_names(self) -> list[str]:
        return [a.alias for a in self.aliases]


class SkillAlias(Base):
    __tablename__ = "skill_alias"
    __table_args__ = (UniqueConstraint("skill_id", "alias", name="uq_skill_alias_skill_alias"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skill.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(100))

    skill: Mapped[Skill] = relationship(back_populates="aliases")


class Education(Base):
    __tablename__ = "education"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), index=True
    )
    institution: Mapped[str] = mapped_column(String(200))
    degree: Mapped[str | None] = mapped_column(String(200))
    field: Mapped[str | None] = mapped_column(String(200))
    start_month: Mapped[str | None] = mapped_column(String(10))
    end_month: Mapped[str | None] = mapped_column(String(10))
    notes: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(default=0)

    profile: Mapped[Profile] = relationship(back_populates="education")


class LanguageSkill(Base):
    __tablename__ = "language_skill"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), index=True
    )
    language: Mapped[str] = mapped_column(String(60))
    proficiency: Mapped[str | None] = mapped_column(String(30))

    profile: Mapped[Profile] = relationship(back_populates="languages")


class Reference(Base):
    """A person who can vouch for you. Never used in letters or sent to a language model."""

    __tablename__ = "reference"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    job_title: Mapped[str | None] = mapped_column(String(200))
    company: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(60))
    relation: Mapped[str | None] = mapped_column(String(200))
    sort_order: Mapped[int] = mapped_column(default=0)

    profile: Mapped[Profile] = relationship(back_populates="references")


# --------------------------------------------------------------------------- postings


class JobPosting(Base):
    __tablename__ = "job_posting"

    id: Mapped[int] = mapped_column(primary_key=True)
    raw_text: Mapped[str] = mapped_column(Text)
    normalized_text: Mapped[str] = mapped_column(Text)
    detected_language: Mapped[str | None] = mapped_column(String(10))
    title: Mapped[str | None] = mapped_column(String(200))
    company: Mapped[str | None] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(200))
    tech_stack: Mapped[list[Any]] = mapped_column(default=list)
    application_instructions: Mapped[str | None] = mapped_column(Text)
    no_cover_letter_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    extraction_method: Mapped[str] = mapped_column(String(20), default="manual")
    extraction_model: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    requirements: Mapped[list[PostingRequirement]] = relationship(
        back_populates="posting",
        cascade="all, delete-orphan",
        order_by="(PostingRequirement.kind, PostingRequirement.sort_order)",
    )
    application: Mapped[Application | None] = relationship(back_populates="posting")


class PostingRequirement(Base):
    __tablename__ = "posting_requirement"
    __table_args__ = (CheckConstraint("kind IN ('required', 'nice_to_have')", name="kind_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    posting_id: Mapped[int] = mapped_column(
        ForeignKey("job_posting.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(default=0)

    posting: Mapped[JobPosting] = relationship(back_populates="requirements")


# --------------------------------------------------------------------------- applications


class Application(Base):
    __tablename__ = "application"
    __table_args__ = (
        CheckConstraint(_status_check(), name="status_valid"),
        Index("ix_application_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    posting_id: Mapped[int | None] = mapped_column(
        ForeignKey("job_posting.id", ondelete="SET NULL"), unique=True
    )
    company: Mapped[str] = mapped_column(String(200))
    job_title: Mapped[str] = mapped_column(String(200))
    url: Mapped[str | None] = mapped_column(String(500))
    location: Mapped[str | None] = mapped_column(String(200))
    date_found: Mapped[date | None] = mapped_column(Date)
    date_applied: Mapped[date | None] = mapped_column(Date)
    deadline: Mapped[date | None] = mapped_column(Date)
    salary_expectation: Mapped[str | None] = mapped_column(String(100))
    contact_person: Mapped[str | None] = mapped_column(String(200))
    contact_email: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default=INITIAL_STATUS.value)
    status_changed_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_follow_up_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    posting: Mapped[JobPosting | None] = relationship(
        back_populates="application", cascade="all, delete-orphan", single_parent=True
    )
    status_history: Mapped[list[StatusHistory]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="(StatusHistory.changed_at, StatusHistory.id)",
    )
    letters: Mapped[list[LetterVersion]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="LetterVersion.version_no",
    )


class StatusHistory(Base):
    __tablename__ = "status_history"
    __table_args__ = (Index("ix_status_history_app_changed", "application_id", "changed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("application.id", ondelete="CASCADE"))
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32))
    changed_at: Mapped[datetime] = mapped_column(default=utcnow)
    note: Mapped[str | None] = mapped_column(Text)

    application: Mapped[Application] = relationship(back_populates="status_history")


# --------------------------------------------------------------------------- letters


class LetterVersion(Base):
    __tablename__ = "letter_version"
    __table_args__ = (
        UniqueConstraint("application_id", "version_no", name="uq_letter_version_app_version"),
        CheckConstraint("origin IN ('generated', 'template', 'edited')", name="origin_valid"),
        CheckConstraint("mode IN ('letter', 'message')", name="mode_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("application.id", ondelete="CASCADE"), index=True
    )
    version_no: Mapped[int] = mapped_column(Integer)
    parent_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("letter_version.id", ondelete="SET NULL")
    )
    origin: Mapped[str] = mapped_column(String(20))
    mode: Mapped[str] = mapped_column(String(20), default="letter")
    body_text: Mapped[str] = mapped_column(Text)
    tone: Mapped[str | None] = mapped_column(String(30))
    length: Mapped[str | None] = mapped_column(String(20))
    language: Mapped[str | None] = mapped_column(String(10))
    provider: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(100))
    is_cloud: Mapped[bool] = mapped_column(Boolean, default=False)
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    fact_ids_used: Mapped[list[Any]] = mapped_column(default=list)
    validation_status: Mapped[str] = mapped_column(String(20), default="passed")
    validation_issues: Mapped[list[Any]] = mapped_column(default=list)
    warnings_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    is_final: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    application: Mapped[Application] = relationship(back_populates="letters")
    gap_items: Mapped[list[GapReportItem]] = relationship(
        back_populates="letter_version", cascade="all, delete-orphan", order_by="GapReportItem.id"
    )


class GapReportItem(Base):
    __tablename__ = "gap_report_item"
    __table_args__ = (
        CheckConstraint("coverage IN ('met', 'partial', 'not_covered')", name="coverage_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    letter_version_id: Mapped[int] = mapped_column(
        ForeignKey("letter_version.id", ondelete="CASCADE"), index=True
    )
    requirement_id: Mapped[int | None] = mapped_column(
        ForeignKey("posting_requirement.id", ondelete="SET NULL")
    )
    requirement_text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20))
    coverage: Mapped[str] = mapped_column(String(20))
    evidence_fact_ids: Mapped[list[Any]] = mapped_column(default=list)
    note: Mapped[str | None] = mapped_column(Text)

    letter_version: Mapped[LetterVersion] = relationship(back_populates="gap_items")


# --------------------------------------------------------------------------- settings


class AppSetting(Base):
    __tablename__ = "app_setting"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(default=dict)
