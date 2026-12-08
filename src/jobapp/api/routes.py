"""API routes used by the React frontend."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from jobapp.api.dependencies import app_context, db_session
from jobapp.api.schemas import (
    AchievementIn,
    ApplicationInputIn,
    ApplicationListItemOut,
    ApplicationOut,
    AvailabilityOut,
    BackupOut,
    ChangeStatusIn,
    ContactIn,
    CreateApplicationIn,
    DashboardOut,
    DuplicateOut,
    EditLetterIn,
    ExportLetterIn,
    ExtractPostingIn,
    ExtractPostingOut,
    FinalizeLetterIn,
    GenerateLetterIn,
    GenerateLetterOut,
    LettersOut,
    MetaOut,
    ProfileImportResult,
    ProfileOut,
    ProfileYamlIn,
    ProfileYamlOut,
    ProviderCheckIn,
    ProviderOut,
    SettingsIn,
    SettingsOut,
    StaleApplicationOut,
)
from jobapp.api.serializers import (
    application_list_item,
    application_out,
    letter_version_out,
    profile_out,
)
from jobapp.app_context import AppContext
from jobapp.db.models import Application
from jobapp.domain.schemas import (
    EducationDoc,
    ExperienceDoc,
    LanguageDoc,
    ParsedPosting,
    PreferencesDoc,
    ProjectDoc,
    ReferenceDoc,
    SkillDoc,
)
from jobapp.domain.status import StatusTransitionError
from jobapp.export.exporter import FORMATS, ExportFormat, export_letter, remaining_placeholders
from jobapp.generation.fact_pack import build_facts
from jobapp.generation.pipeline import generate_letter
from jobapp.llm.base import LLMError
from jobapp.llm.registry import PROVIDERS, build_provider, model_for, provider_status
from jobapp.posting.parser import parse_posting
from jobapp.services import application_service, letter_service, profile_service, reminders, stats
from jobapp.services.application_service import ApplicationInput
from jobapp.services.csv_export import write_applications_csv
from jobapp.services.letter_service import FinalizeBlockedError, LetterNotReadyError
from jobapp.services.settings_service import (
    give_cloud_consent,
    load_settings,
    save_settings,
)

router = APIRouter(prefix="/api")
SessionDep = Annotated[Session, Depends(db_session)]
ContextDep = Annotated[AppContext, Depends(app_context)]


def _provider(key: str) -> ProviderOut:
    info = PROVIDERS[key]
    return ProviderOut(
        key=info.key,
        label=info.label,
        is_local=info.is_local,
        description=info.description,
    )


def _application_input(data: ApplicationInputIn) -> ApplicationInput:
    return ApplicationInput(**data.model_dump())


def _get_application(session: Session, app_id: int) -> Application:
    try:
        return application_service.get_application(session, app_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _require_cloud_confirmation(ctx: AppContext, session: Session, confirmed: bool) -> None:
    settings = load_settings(session)
    info = PROVIDERS[settings.provider]
    if not info.is_local and not confirmed:
        raise HTTPException(
            status_code=409,
            detail=f"Confirmation is required before sending data to {info.label}.",
        )


@router.get("/meta", response_model=MetaOut)
def meta(ctx: ContextDep, session: SessionDep) -> MetaOut:
    settings = load_settings(session)
    provider = PROVIDERS[settings.provider]
    return MetaOut(
        demo=ctx.demo,
        providers=[_provider(key) for key in PROVIDERS],
        provider=settings.provider,
        privacy_label=f"{'Local' if provider.is_local else 'Cloud'}: {provider.label}",
        data_folder=str(ctx.paths.root),
        database=str(ctx.paths.db_file),
        exports=str(ctx.paths.exports),
    )


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(session: SessionDep) -> DashboardOut:
    settings = load_settings(session)
    data = stats.dashboard_stats(session)
    stale = reminders.stale_applications(session, settings.reminder_days)
    profile = profile_service.get_profile(session)
    return DashboardOut(
        total=data.total,
        counts_by_status=data.counts_by_status,
        per_week=data.per_week,
        ever_applied=data.ever_applied,
        responded=data.responded,
        interviews=data.interviews,
        rejections=data.rejections,
        response_rate=data.response_rate,
        rejection_rate=data.rejection_rate,
        weeks=data.weeks,
        reminder_days=settings.reminder_days,
        profile_problems=profile_service.readiness_problems(profile),
        stale=[
            StaleApplicationOut(
                id=app.id,
                company=app.company,
                job_title=app.job_title,
                idle_days=reminders.days_since_activity(app),
            )
            for app in stale
        ],
    )


@router.get("/applications", response_model=list[ApplicationListItemOut])
def list_applications(
    session: SessionDep,
    search: str | None = None,
    statuses: Annotated[list[str] | None, Query()] = None,
    sort: str = "date_found_desc",
) -> list[ApplicationListItemOut]:
    if sort not in application_service._SORTS:
        raise HTTPException(status_code=422, detail=f"Unknown sort order: {sort}")
    settings = load_settings(session)
    apps = application_service.list_applications(
        session,
        search=search,
        statuses=statuses,
        sort=sort,  # type: ignore[arg-type]
    )
    return [application_list_item(app, settings.reminder_days) for app in apps]


@router.get("/applications/duplicates", response_model=list[DuplicateOut])
def application_duplicates(
    session: SessionDep,
    company: str | None = None,
    job_title: str | None = None,
    url: str | None = None,
) -> list[DuplicateOut]:
    return [
        DuplicateOut(id=app.id, company=app.company, job_title=app.job_title, status=app.status)
        for app in application_service.find_duplicates(
            session, url=url, company=company, job_title=job_title
        )
    ]


@router.post("/applications", response_model=ApplicationOut, status_code=201)
def create_application(body: CreateApplicationIn, session: SessionDep) -> ApplicationOut:
    duplicates = application_service.find_duplicates(
        session,
        url=body.application.url,
        company=body.application.company,
        job_title=body.application.job_title,
    )
    if duplicates and not body.allow_duplicate:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Possible duplicate application.",
                "duplicates": [
                    DuplicateOut(
                        id=app.id,
                        company=app.company,
                        job_title=app.job_title,
                        status=app.status,
                    ).model_dump()
                    for app in duplicates
                ],
            },
        )
    app = application_service.create_application(
        session,
        _application_input(body.application),
        posting=body.posting,
        raw_posting=body.raw_posting,
        normalized_posting=body.normalized_posting,
    )
    session.flush()
    settings = load_settings(session)
    return application_out(app, settings.reminder_days)


@router.get("/applications/export/csv")
def export_applications_csv(
    ctx: ContextDep,
    session: SessionDep,
    search: str | None = None,
    statuses: Annotated[list[str] | None, Query()] = None,
    sort: str = "date_found_desc",
) -> FileResponse:
    if sort not in application_service._SORTS:
        raise HTTPException(status_code=422, detail=f"Unknown sort order: {sort}")
    apps = application_service.list_applications(
        session,
        search=search,
        statuses=statuses,
        sort=sort,  # type: ignore[arg-type]
    )
    path = write_applications_csv(
        apps, ctx.paths.exports / f"applications_{date.today().isoformat()}.csv"
    )
    return FileResponse(path, filename=path.name, media_type="text/csv")


@router.get("/applications/{app_id}", response_model=ApplicationOut)
def get_application(app_id: int, session: SessionDep) -> ApplicationOut:
    app = _get_application(session, app_id)
    settings = load_settings(session)
    return application_out(app, settings.reminder_days)


@router.put("/applications/{app_id}", response_model=ApplicationOut)
def update_application(
    app_id: int, body: ApplicationInputIn, session: SessionDep
) -> ApplicationOut:
    app = application_service.update_application(session, app_id, _application_input(body))
    settings = load_settings(session)
    return application_out(app, settings.reminder_days)


@router.put("/applications/{app_id}/posting", response_model=ApplicationOut)
def update_posting(app_id: int, body: ParsedPosting, session: SessionDep) -> ApplicationOut:
    application_service.update_posting(session, app_id, body)
    app = _get_application(session, app_id)
    return application_out(app, load_settings(session).reminder_days)


@router.post("/applications/{app_id}/status", response_model=ApplicationOut)
def change_status(app_id: int, body: ChangeStatusIn, session: SessionDep) -> ApplicationOut:
    try:
        application_service.change_status(
            session, app_id, body.status, note=body.note, reopen=body.reopen
        )
    except (StatusTransitionError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    app = _get_application(session, app_id)
    return application_out(app, load_settings(session).reminder_days)


@router.post("/applications/{app_id}/follow-up", response_model=ApplicationOut)
def mark_followed_up(app_id: int, session: SessionDep) -> ApplicationOut:
    application_service.mark_followed_up(session, app_id)
    return application_out(_get_application(session, app_id), load_settings(session).reminder_days)


@router.delete("/applications/{app_id}", status_code=204)
def delete_application(app_id: int, session: SessionDep) -> None:
    _get_application(session, app_id)
    application_service.delete_application(session, app_id)


@router.post("/postings/extract", response_model=ExtractPostingOut)
async def extract_posting(
    body: ExtractPostingIn, ctx: ContextDep, session: SessionDep
) -> ExtractPostingOut:
    _require_cloud_confirmation(ctx, session, body.cloud_confirmed)
    settings = load_settings(session)
    provider = build_provider(settings.provider, ctx.settings, settings)
    result = await run_in_threadpool(parse_posting, body.text, provider)
    return ExtractPostingOut(parsed=result.parsed, normalized_text=result.normalized.text)


@router.get("/profile", response_model=ProfileOut | None)
def get_profile(session: SessionDep) -> ProfileOut | None:
    return profile_out(profile_service.get_profile(session))


@router.put("/profile/contact", response_model=ProfileOut)
def save_contact(body: ContactIn, session: SessionDep) -> ProfileOut:
    profile_service.save_contact(session, body.contact, body.summary)
    result = profile_out(profile_service.get_profile(session))
    assert result is not None
    return result


@router.put("/profile/preferences", response_model=ProfileOut)
def save_preferences(body: PreferencesDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_preferences(session, body)
    result = profile_out(profile_service.get_profile(session))
    assert result is not None
    return result


@router.post("/profile/experiences", response_model=ProfileOut)
def create_experience(body: ExperienceDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_experience(session, body)
    return _profile_required(session)


@router.put("/profile/experiences/{item_id}", response_model=ProfileOut)
def update_experience(item_id: int, body: ExperienceDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_experience(session, body, item_id)
    return _profile_required(session)


@router.post("/profile/projects", response_model=ProfileOut)
def create_project(body: ProjectDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_project(session, body)
    return _profile_required(session)


@router.put("/profile/projects/{item_id}", response_model=ProfileOut)
def update_project(item_id: int, body: ProjectDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_project(session, body, item_id)
    return _profile_required(session)


@router.post("/profile/achievements", response_model=ProfileOut)
def create_achievement(body: AchievementIn, session: SessionDep) -> ProfileOut:
    profile_service.save_achievement(
        session,
        body.achievement,
        experience_id=body.experience_id,
        project_id=body.project_id,
    )
    return _profile_required(session)


@router.put("/profile/achievements/{item_id}", response_model=ProfileOut)
def update_achievement(item_id: int, body: AchievementIn, session: SessionDep) -> ProfileOut:
    profile_service.save_achievement(
        session,
        body.achievement,
        item_id,
        experience_id=body.experience_id,
        project_id=body.project_id,
    )
    return _profile_required(session)


@router.post("/profile/skills", response_model=ProfileOut)
def create_skill(body: SkillDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_skill(session, body)
    return _profile_required(session)


@router.put("/profile/skills/{item_id}", response_model=ProfileOut)
def update_skill(item_id: int, body: SkillDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_skill(session, body, item_id)
    return _profile_required(session)


@router.post("/profile/education", response_model=ProfileOut)
def create_education(body: EducationDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_education(session, body)
    return _profile_required(session)


@router.put("/profile/education/{item_id}", response_model=ProfileOut)
def update_education(item_id: int, body: EducationDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_education(session, body, item_id)
    return _profile_required(session)


@router.post("/profile/languages", response_model=ProfileOut)
def create_language(body: LanguageDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_language(session, body)
    return _profile_required(session)


@router.put("/profile/languages/{item_id}", response_model=ProfileOut)
def update_language(item_id: int, body: LanguageDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_language(session, body, item_id)
    return _profile_required(session)


@router.post("/profile/references", response_model=ProfileOut)
def create_reference(body: ReferenceDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_reference(session, body)
    return _profile_required(session)


@router.put("/profile/references/{item_id}", response_model=ProfileOut)
def update_reference(item_id: int, body: ReferenceDoc, session: SessionDep) -> ProfileOut:
    profile_service.save_reference(session, body, item_id)
    return _profile_required(session)


ProfileKind = Literal[
    "experience", "project", "achievement", "skill", "education", "language", "reference"
]


@router.delete("/profile/{kind}/{item_id}", status_code=204)
def delete_profile_item(kind: ProfileKind, item_id: int, session: SessionDep) -> None:
    profile_service.delete_item(session, kind, item_id)


def _profile_required(session: Session) -> ProfileOut:
    result = profile_out(profile_service.get_profile(session))
    if result is None:
        raise HTTPException(status_code=404, detail="No profile stored yet.")
    return result


@router.get("/profile/yaml", response_model=ProfileYamlOut)
def export_profile_yaml(session: SessionDep) -> ProfileYamlOut:
    try:
        return ProfileYamlOut(text=profile_service.export_profile_yaml(session))
    except LookupError:
        return ProfileYamlOut(text="")


@router.post("/profile/yaml/validate", response_model=ProfileImportResult)
def validate_profile_yaml(body: ProfileYamlIn) -> ProfileImportResult:
    try:
        return ProfileImportResult(profile=profile_service.parse_profile_yaml(body.text))
    except profile_service.ProfileImportError as exc:
        raise HTTPException(status_code=422, detail={"errors": exc.errors}) from exc


@router.put("/profile/yaml", response_model=ProfileOut)
def import_profile_yaml(body: ProfileYamlIn, session: SessionDep) -> ProfileOut:
    try:
        profile = profile_service.import_profile_yaml(session, body.text)
    except profile_service.ProfileImportError as exc:
        raise HTTPException(status_code=422, detail={"errors": exc.errors}) from exc
    result = profile_out(profile)
    assert result is not None
    return result


@router.get("/settings", response_model=SettingsOut)
def get_settings(ctx: ContextDep, session: SessionDep) -> SettingsOut:
    current = load_settings(session)
    return SettingsOut(
        provider=current.provider,
        reminder_days=current.reminder_days,
        anthropic_model=current.anthropic_model,
        gemini_model=current.gemini_model,
        ollama_model=current.ollama_model,
        cloud_consent_at=current.cloud_consent_at,
        providers=[_provider(key) for key in PROVIDERS],
        effective_models={
            key: model_for(key, ctx.settings, current) for key in ("anthropic", "gemini", "ollama")
        },
    )


@router.put("/settings", response_model=SettingsOut)
def update_settings(body: SettingsIn, ctx: ContextDep, session: SessionDep) -> SettingsOut:
    if body.provider not in PROVIDERS:
        raise HTTPException(status_code=422, detail=f"Unknown provider {body.provider!r}.")
    current = load_settings(session)
    if not PROVIDERS[body.provider].is_local and not current.has_cloud_consent:
        if not body.cloud_consent_confirmed:
            raise HTTPException(status_code=409, detail="Cloud-provider consent is required.")
        current = give_cloud_consent(session)
    current.provider = body.provider
    current.reminder_days = body.reminder_days
    current.anthropic_model = body.anthropic_model
    current.gemini_model = body.gemini_model
    current.ollama_model = body.ollama_model
    save_settings(session, current)
    return get_settings(ctx, session)


@router.post("/settings/availability/{provider}", response_model=AvailabilityOut)
async def check_provider_availability(
    provider: str,
    body: ProviderCheckIn,
    ctx: ContextDep,
    session: SessionDep,
) -> AvailabilityOut:
    if provider not in PROVIDERS:
        raise HTTPException(status_code=404, detail=f"Unknown provider {provider!r}.")
    current = load_settings(session)
    current.anthropic_model = body.anthropic_model
    current.gemini_model = body.gemini_model
    current.ollama_model = body.ollama_model
    ok, message = await run_in_threadpool(provider_status, provider, ctx.settings, current)
    return AvailabilityOut(ok=ok, message=message)


@router.post("/settings/backup", response_model=BackupOut)
def backup_database(ctx: ContextDep) -> BackupOut:
    path = ctx.db.backup(ctx.paths.backups)
    return BackupOut(path=str(path) if path else None)


@router.get("/applications/{app_id}/letters", response_model=LettersOut)
def get_letters(app_id: int, ctx: ContextDep, session: SessionDep) -> LettersOut:
    app = _get_application(session, app_id)
    defaults = letter_service.default_options(session)
    profile = profile_service.get_profile(session)
    problems = profile_service.readiness_problems(profile)
    current = load_settings(session)
    fact_text = (
        {fact.id: fact.text for fact in build_facts(profile_service.profile_to_doc(profile)).facts}
        if profile
        else {}
    )
    return LettersOut(
        defaults=defaults,
        profile_problems=problems,
        no_cover_letter=bool(app.posting and app.posting.no_cover_letter_flag),
        has_posting=bool(app.posting and app.posting.requirements),
        provider=_provider(current.provider),
        fact_text=fact_text,
        versions=[letter_version_out(version) for version in app.letters],
    )


@router.post("/applications/{app_id}/letters", response_model=GenerateLetterOut)
async def generate_letter_version(
    app_id: int,
    body: GenerateLetterIn,
    ctx: ContextDep,
    session: SessionDep,
) -> GenerateLetterOut:
    _get_application(session, app_id)
    try:
        profile, job = letter_service.prepare_generation(session, app_id)
    except LetterNotReadyError as exc:
        raise HTTPException(status_code=409, detail={"problems": exc.problems}) from exc
    current = load_settings(session)
    provider = (
        None if body.use_template else build_provider(current.provider, ctx.settings, current)
    )
    if (
        provider is not None
        and not PROVIDERS[current.provider].is_local
        and not body.cloud_confirmed
    ):
        raise HTTPException(
            status_code=409,
            detail="Confirmation is required before generating with a cloud provider.",
        )
    try:
        result = await run_in_threadpool(generate_letter, profile, job, body.options, provider)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    version = letter_service.save_generation(session, app_id, result, body.options)
    return GenerateLetterOut(version=letter_version_out(version), notes=result.notes)


@router.post("/applications/{app_id}/letters/{version_id}/edit", response_model=GenerateLetterOut)
def edit_letter(
    app_id: int, version_id: int, body: EditLetterIn, session: SessionDep
) -> GenerateLetterOut:
    app = _get_application(session, app_id)
    if not any(version.id == version_id for version in app.letters):
        raise HTTPException(status_code=404, detail="Letter version not found for application.")
    version = letter_service.save_edited_version(session, app_id, body.body, version_id)
    return GenerateLetterOut(version=letter_version_out(version), notes=[])


@router.post("/applications/{app_id}/letters/{version_id}/finalize")
def finalize_letter(
    app_id: int,
    version_id: int,
    body: FinalizeLetterIn,
    session: SessionDep,
) -> GenerateLetterOut:
    app = _get_application(session, app_id)
    if not any(version.id == version_id for version in app.letters):
        raise HTTPException(status_code=404, detail="Letter version not found for application.")
    try:
        version = letter_service.mark_final(session, version_id, acknowledge=body.acknowledge)
    except FinalizeBlockedError as exc:
        raise HTTPException(
            status_code=409,
            detail={"message": str(exc), "acknowledgement_required": True},
        ) from exc
    return GenerateLetterOut(version=letter_version_out(version), notes=[])


@router.post("/applications/{app_id}/letters/{version_id}/export/{fmt}")
def export_letter_version(
    app_id: int,
    version_id: int,
    fmt: ExportFormat,
    body: ExportLetterIn,
    ctx: ContextDep,
    session: SessionDep,
) -> FileResponse:
    if fmt not in FORMATS:
        raise HTTPException(status_code=404, detail=f"Unsupported format {fmt!r}.")
    app = _get_application(session, app_id)
    version = next((item for item in app.letters if item.id == version_id), None)
    if version is None:
        raise HTTPException(status_code=404, detail="Letter version not found for application.")
    if not body.body_unchanged:
        raise HTTPException(
            status_code=409,
            detail="Save edits as a new version before exporting.",
        )
    placeholders = remaining_placeholders(version.body_text)
    if placeholders and not body.placeholders_confirmed:
        raise HTTPException(
            status_code=409,
            detail={"message": "Letter contains placeholders.", "placeholders": placeholders},
        )
    path = export_letter(
        version.body_text,
        fmt,
        ctx.paths.exports,
        company=app.company,
        title=app.job_title,
        version_no=version.version_no,
        day=date.today(),
    )
    return FileResponse(path, filename=path.name)


@router.get("/health", include_in_schema=False)
def health() -> PlainTextResponse:
    return PlainTextResponse("ok")
