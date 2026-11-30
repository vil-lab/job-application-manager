"""Letter versions: build generation inputs from the DB and persist results."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from jobapp.db.models import Application, GapReportItem, LetterVersion
from jobapp.domain.schemas import (
    GapHandling,
    GenerationOptions,
    Length,
    Mode,
    ProfileDoc,
    Requirement,
    Tone,
)
from jobapp.generation.pipeline import GenerationResult, JobContext, validate_edited_text
from jobapp.services import profile_service
from jobapp.services.application_service import get_application


class LetterNotReadyError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__(" ".join(problems))
        self.problems = problems


class FinalizeBlockedError(ValueError):
    """A version with unresolved grounding errors cannot be final without acknowledgement."""


def job_context(app: Application) -> JobContext:
    posting = app.posting
    requirements: list[Requirement] = []
    if posting is not None:
        counters = {"required": 0, "nice_to_have": 0}
        for r in sorted(posting.requirements, key=lambda r: (r.kind != "required", r.sort_order)):
            counters[r.kind] += 1
            prefix = "R" if r.kind == "required" else "N"
            requirements.append(
                Requirement(
                    req_id=f"{prefix}{counters[r.kind]}",
                    kind=r.kind,
                    text=r.text,
                    db_id=r.id,
                )
            )
    return JobContext(
        title=app.job_title or (posting.title if posting else None),
        company=app.company or (posting.company if posting else None),
        posting_text=posting.normalized_text if posting else "",
        requirements=requirements,
        tech_stack=list(posting.tech_stack) if posting else [],
        contact_person=app.contact_person,
    )


def default_options(session: Session) -> GenerationOptions:
    profile = profile_service.get_profile(session)
    prefs = profile.preferences if profile else None
    if prefs is None:
        return GenerationOptions()
    return GenerationOptions(
        tone=Tone(prefs.default_tone),
        length=Length(prefs.default_length),
        language=prefs.default_language,
        gap_handling=GapHandling(prefs.gap_handling),
    )


def prepare_generation(session: Session, app_id: int) -> tuple[ProfileDoc, JobContext]:
    profile = profile_service.get_profile(session)
    problems = profile_service.readiness_problems(profile)
    if problems or profile is None:
        raise LetterNotReadyError(problems)
    app = get_application(session, app_id)
    return profile_service.profile_to_doc(profile), job_context(app)


def _next_version_no(session: Session, app_id: int) -> int:
    current = session.scalar(
        select(func.max(LetterVersion.version_no)).where(LetterVersion.application_id == app_id)
    )
    return int(current or 0) + 1


def save_generation(
    session: Session,
    app_id: int,
    result: GenerationResult,
    options: GenerationOptions,
) -> LetterVersion:
    version = LetterVersion(
        application_id=app_id,
        version_no=_next_version_no(session, app_id),
        origin=result.origin,
        mode=options.mode.value,
        body_text=result.body_text,
        tone=options.tone.value,
        length=options.length.value,
        language=options.language,
        provider=result.provider,
        model=result.model,
        is_cloud=result.is_cloud,
        prompt_version=result.prompt_version,
        fact_ids_used=result.fact_ids_used,
        validation_status=result.report.status,
        validation_issues=result.report.to_json(),
    )
    version.gap_items = [
        GapReportItem(
            requirement_id=g.requirement_db_id,
            requirement_text=g.requirement_text,
            kind=g.kind,
            coverage=g.coverage.value,
            evidence_fact_ids=list(g.fact_ids),
            note=g.note,
        )
        for g in result.gap_items
    ]
    session.add(version)
    session.flush()
    return version


def save_edited_version(
    session: Session, app_id: int, text: str, parent_version_id: int | None
) -> LetterVersion:
    """Store a user edit as a new version, re-validated against the whole profile."""
    if not text.strip():
        raise ValueError("The letter is empty.")
    profile = profile_service.get_profile(session)
    app = get_application(session, app_id)
    parent = session.get(LetterVersion, parent_version_id) if parent_version_id else None
    issues: list[dict[str, str]] = []
    status = "passed"
    if profile is not None:
        report = validate_edited_text(
            profile_service.profile_to_doc(profile), job_context(app), text
        )
        issues, status = report.to_json(), report.status
    version = LetterVersion(
        application_id=app_id,
        version_no=_next_version_no(session, app_id),
        parent_version_id=parent.id if parent else None,
        origin="edited",
        mode=parent.mode if parent else Mode.LETTER.value,
        body_text=text.strip() + "\n",
        tone=parent.tone if parent else None,
        length=parent.length if parent else None,
        language=parent.language if parent else "en",
        provider=parent.provider if parent else None,
        model=parent.model if parent else None,
        is_cloud=parent.is_cloud if parent else False,
        prompt_version=parent.prompt_version if parent else None,
        fact_ids_used=list(parent.fact_ids_used) if parent else [],
        validation_status=status,
        validation_issues=issues,
    )
    if parent is not None:
        version.gap_items = [
            GapReportItem(
                requirement_id=g.requirement_id,
                requirement_text=g.requirement_text,
                kind=g.kind,
                coverage=g.coverage,
                evidence_fact_ids=list(g.evidence_fact_ids),
                note=g.note,
            )
            for g in parent.gap_items
        ]
    session.add(version)
    session.flush()
    return version


def mark_final(session: Session, version_id: int, *, acknowledge: bool = False) -> LetterVersion:
    version = session.get_one(LetterVersion, version_id)
    if version.validation_status == "failed" and not (acknowledge or version.warnings_acknowledged):
        raise FinalizeBlockedError(
            "This version has sentences that may not be supported by your profile. Review and "
            "confirm them before marking it final."
        )
    if acknowledge:
        version.warnings_acknowledged = True
    for other in session.scalars(
        select(LetterVersion).where(LetterVersion.application_id == version.application_id)
    ):
        other.is_final = other.id == version.id
    session.flush()
    return version


def get_version(session: Session, version_id: int) -> LetterVersion:
    return session.get_one(LetterVersion, version_id)
