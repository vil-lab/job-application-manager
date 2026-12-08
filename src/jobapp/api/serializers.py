"""Convert ORM entities into explicit API response models."""

from __future__ import annotations

from jobapp.api.schemas import (
    AchievementOut,
    ApplicationListItemOut,
    ApplicationOut,
    EducationOut,
    ExperienceOut,
    GapItemOut,
    LanguageOut,
    LetterVersionOut,
    PostingOut,
    ProfileOut,
    ProjectOut,
    ReferenceOut,
    RequirementOut,
    SkillOut,
    StatusHistoryOut,
)
from jobapp.db.models import Achievement, Application, LetterVersion, Profile
from jobapp.domain.schemas import ContactDoc, PreferencesDoc, ReferenceDoc
from jobapp.services import reminders


def _achievement(item: Achievement) -> AchievementOut:
    return AchievementOut(
        id=item.id,
        text=item.text,
        metric=item.metric_value,
        metric_context=item.metric_context,
        tags=item.tag_names,
        active=item.is_active,
    )


def profile_out(profile: Profile | None) -> ProfileOut | None:
    if profile is None:
        return None
    preferences = profile.preferences
    return ProfileOut(
        contact=ContactDoc(
            full_name=profile.full_name,
            headline=profile.headline,
            email=profile.email,
            phone=profile.phone,
            location=profile.location,
            website=profile.website,
            linkedin=profile.linkedin,
            github=profile.github,
        ),
        summary=profile.summary,
        preferences=PreferencesDoc(
            tone=preferences.default_tone,
            length=preferences.default_length,
            language=preferences.default_language,
            gap_handling=preferences.gap_handling,
            signature=preferences.signature,
        )
        if preferences
        else PreferencesDoc(),
        experience=[
            ExperienceOut(
                id=item.id,
                company=item.company,
                role=item.role,
                location=item.location,
                start=item.start_month,
                end=item.end_month,
                employment_type=item.employment_type,
                description=item.description,
                achievements=[_achievement(a) for a in item.achievements],
            )
            for item in profile.experiences
        ],
        projects=[
            ProjectOut(
                id=item.id,
                name=item.name,
                description=item.description,
                url=item.url,
                start=item.start_month,
                end=item.end_month,
                achievements=[_achievement(a) for a in item.achievements],
            )
            for item in profile.projects
        ],
        achievements=[
            _achievement(item)
            for item in profile.achievements
            if item.experience_id is None and item.project_id is None
        ],
        skills=[
            SkillOut(
                id=item.id,
                name=item.name,
                category=item.category,
                level=item.level,
                years=item.years,
                aliases=item.alias_names,
            )
            for item in profile.skills
        ],
        education=[
            EducationOut(
                id=item.id,
                institution=item.institution,
                degree=item.degree,
                field=item.field,
                start=item.start_month,
                end=item.end_month,
                notes=item.notes,
            )
            for item in profile.education
        ],
        languages=[
            LanguageOut(id=item.id, language=item.language, proficiency=item.proficiency)
            for item in profile.languages
        ],
        references=[
            ReferenceOut(
                id=item.id,
                **ReferenceDoc(
                    name=item.name,
                    job_title=item.job_title,
                    company=item.company,
                    email=item.email,
                    phone=item.phone,
                    relation=item.relation,
                ).model_dump(),
            )
            for item in profile.references
        ],
    )


def posting_out(app: Application) -> PostingOut | None:
    posting = app.posting
    if posting is None:
        return None
    requirements = sorted(posting.requirements, key=lambda item: (item.kind, item.sort_order))
    return PostingOut(
        raw_text=posting.raw_text,
        normalized_text=posting.normalized_text,
        title=posting.title,
        company=posting.company,
        location=posting.location,
        requirements=[item.text for item in requirements if item.kind == "required"],
        nice_to_haves=[item.text for item in requirements if item.kind == "nice_to_have"],
        tech_stack=[str(value) for value in posting.tech_stack],
        application_instructions=posting.application_instructions,
        no_cover_letter=posting.no_cover_letter_flag,
        language=posting.detected_language,
        method=posting.extraction_method,
        model=posting.extraction_model,
        requirement_rows=[
            RequirementOut(
                id=item.id,
                kind=item.kind,
                text=item.text,
                sort_order=item.sort_order,
            )
            for item in requirements
        ],
    )


def application_list_item(app: Application, reminder_days: int) -> ApplicationListItemOut:
    return ApplicationListItemOut(
        id=app.id,
        company=app.company,
        job_title=app.job_title,
        status=app.status,
        location=app.location,
        date_found=app.date_found,
        date_applied=app.date_applied,
        deadline=app.deadline,
        stale=reminders.is_stale(app, reminder_days),
        idle_days=reminders.days_since_activity(app),
    )


def application_out(app: Application, reminder_days: int) -> ApplicationOut:
    return ApplicationOut(
        **{
            "id": app.id,
            "company": app.company,
            "job_title": app.job_title,
            "url": app.url,
            "location": app.location,
            "date_found": app.date_found,
            "date_applied": app.date_applied,
            "deadline": app.deadline,
            "salary_expectation": app.salary_expectation,
            "contact_person": app.contact_person,
            "contact_email": app.contact_email,
            "notes": app.notes,
            "status": app.status,
            "status_changed_at": app.status_changed_at,
            "last_follow_up_at": app.last_follow_up_at,
            "created_at": app.created_at,
            "updated_at": app.updated_at,
            "posting": posting_out(app),
            "status_history": [
                StatusHistoryOut(
                    id=item.id,
                    from_status=item.from_status,
                    to_status=item.to_status,
                    changed_at=item.changed_at,
                    note=item.note,
                )
                for item in app.status_history
            ],
            "stale": reminders.is_stale(app, reminder_days),
            "idle_days": reminders.days_since_activity(app),
        }
    )


def letter_version_out(version: LetterVersion) -> LetterVersionOut:
    issues = version.validation_issues
    return LetterVersionOut(
        id=version.id,
        version_no=version.version_no,
        origin=version.origin,
        mode=version.mode,
        body_text=version.body_text,
        tone=version.tone,
        length=version.length,
        language=version.language,
        provider=version.provider,
        model=version.model,
        is_cloud=version.is_cloud,
        prompt_version=version.prompt_version,
        fact_ids_used=[str(item) for item in version.fact_ids_used],
        validation_status=version.validation_status,
        validation_issues=[
            {str(key): str(value) for key, value in issue.items()}
            for issue in issues
            if isinstance(issue, dict)
        ],
        warnings_acknowledged=version.warnings_acknowledged,
        is_final=version.is_final,
        created_at=version.created_at,
        gap_items=[
            GapItemOut(
                id=item.id,
                requirement_text=item.requirement_text,
                kind=item.kind,
                coverage=item.coverage,
                evidence_fact_ids=[str(value) for value in item.evidence_fact_ids],
                note=item.note,
            )
            for item in version.gap_items
        ],
    )
