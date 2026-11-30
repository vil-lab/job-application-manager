"""Applications: CRUD, status changes with history, search/filter/sort."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from jobapp.db.models import (
    Application,
    JobPosting,
    LetterVersion,
    PostingRequirement,
    StatusHistory,
)
from jobapp.domain.schemas import ParsedPosting
from jobapp.domain.status import (
    INITIAL_STATUS,
    ApplicationStatus,
    check_transition,
    parse_status,
)
from jobapp.domain.timeutil import to_local_date, utcnow

SortKey = Literal[
    "date_found_desc",
    "date_found_asc",
    "date_applied_desc",
    "date_applied_asc",
    "updated_desc",
    "company_asc",
]

EDITABLE_FIELDS = (
    "company",
    "job_title",
    "url",
    "location",
    "date_found",
    "date_applied",
    "deadline",
    "salary_expectation",
    "contact_person",
    "contact_email",
    "notes",
)


@dataclass
class ApplicationInput:
    company: str
    job_title: str
    url: str | None = None
    location: str | None = None
    date_found: date | None = None
    date_applied: date | None = None
    deadline: date | None = None
    salary_expectation: str | None = None
    contact_person: str | None = None
    contact_email: str | None = None
    notes: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def cleaned(self) -> dict[str, Any]:
        data = {name: getattr(self, name) for name in EDITABLE_FIELDS}
        for key, value in data.items():
            if isinstance(value, str):
                value = value.strip()
                data[key] = value or None
        if not data["company"] or not data["job_title"]:
            raise ValueError("Company and job title are required.")
        return data


def _detail_options() -> list[Any]:
    return [
        selectinload(Application.status_history),
        selectinload(Application.posting).selectinload(JobPosting.requirements),
        selectinload(Application.letters).selectinload(LetterVersion.gap_items),
    ]


def get_application(session: Session, app_id: int) -> Application:
    app = session.scalars(
        select(Application).where(Application.id == app_id).options(*_detail_options())
    ).first()
    if app is None:
        raise LookupError(f"Application {app_id} not found")
    return app


def create_application(
    session: Session,
    data: ApplicationInput,
    *,
    posting: ParsedPosting | None = None,
    raw_posting: str | None = None,
    normalized_posting: str | None = None,
    now: datetime | None = None,
) -> Application:
    now = now or utcnow()
    values = data.cleaned()
    if values["date_found"] is None:
        values["date_found"] = to_local_date(now)
    app = Application(
        **values,
        status=INITIAL_STATUS.value,
        status_changed_at=now,
        created_at=now,
        updated_at=now,
    )
    if raw_posting or posting:
        app.posting = build_posting(posting or ParsedPosting(), raw_posting, normalized_posting)
    app.status_history.append(
        StatusHistory(from_status=None, to_status=INITIAL_STATUS.value, changed_at=now)
    )
    session.add(app)
    session.flush()
    return app


def _requirements(parsed: ParsedPosting) -> list[PostingRequirement]:
    return [
        PostingRequirement(kind="required", text=t.strip(), sort_order=i)
        for i, t in enumerate(parsed.requirements)
        if t.strip()
    ] + [
        PostingRequirement(kind="nice_to_have", text=t.strip(), sort_order=i)
        for i, t in enumerate(parsed.nice_to_haves)
        if t.strip()
    ]


def _apply_posting_fields(posting: JobPosting, parsed: ParsedPosting) -> None:
    posting.detected_language = parsed.language
    posting.title = parsed.title
    posting.company = parsed.company
    posting.location = parsed.location
    posting.tech_stack = list(parsed.tech_stack)
    posting.application_instructions = parsed.application_instructions
    posting.no_cover_letter_flag = parsed.no_cover_letter
    posting.extraction_method = parsed.method
    posting.extraction_model = parsed.model


def build_posting(
    parsed: ParsedPosting, raw: str | None, normalized: str | None = None
) -> JobPosting:
    raw = raw or ""
    posting = JobPosting(
        raw_text=raw, normalized_text=normalized if normalized is not None else raw
    )
    _apply_posting_fields(posting, parsed)
    posting.requirements = _requirements(parsed)
    return posting


def update_posting(session: Session, app_id: int, parsed: ParsedPosting) -> JobPosting:
    """Replace the extracted fields/requirements (user corrections)."""
    app = get_application(session, app_id)
    if app.posting is None:
        app.posting = build_posting(parsed, "")
    else:
        _apply_posting_fields(app.posting, parsed)
        app.posting.requirements = _requirements(parsed)
    session.flush()
    return app.posting


def update_application(session: Session, app_id: int, data: ApplicationInput) -> Application:
    app = get_application(session, app_id)
    for key, value in data.cleaned().items():
        setattr(app, key, value)
    app.updated_at = utcnow()
    session.flush()
    return app


def delete_application(session: Session, app_id: int) -> None:
    app = session.get(Application, app_id)
    if app is not None:
        session.delete(app)
        session.flush()


def change_status(
    session: Session,
    app_id: int,
    new_status: ApplicationStatus | str,
    *,
    note: str | None = None,
    reopen: bool = False,
    now: datetime | None = None,
) -> bool:
    """The only supported way to change a status. Returns False for a no-op."""
    app = get_application(session, app_id)
    target = parse_status(new_status)
    if not check_transition(app.status, target, reopen=reopen):
        return False
    now = now or utcnow()
    session.add(
        StatusHistory(
            application_id=app.id,
            from_status=app.status,
            to_status=target.value,
            changed_at=now,
            note=(note or "").strip() or None,
        )
    )
    app.status = target.value
    app.status_changed_at = now
    app.updated_at = now
    if target == ApplicationStatus.APPLIED and app.date_applied is None:
        app.date_applied = to_local_date(now)
    session.flush()
    session.expire(app, ["status_history"])
    return True


def mark_followed_up(session: Session, app_id: int, *, now: datetime | None = None) -> None:
    app = get_application(session, app_id)
    app.last_follow_up_at = now or utcnow()
    session.flush()


def find_duplicates(
    session: Session,
    *,
    url: str | None,
    company: str | None,
    job_title: str | None,
    exclude_id: int | None = None,
) -> list[Application]:
    conditions = []
    if url and url.strip():
        conditions.append(Application.url == url.strip())
    if company and job_title:
        conditions.append(
            (func.lower(Application.company) == company.strip().lower())
            & (func.lower(Application.job_title) == job_title.strip().lower())
        )
    if not conditions:
        return []
    stmt = select(Application).where(or_(*conditions))
    if exclude_id is not None:
        stmt = stmt.where(Application.id != exclude_id)
    return list(session.scalars(stmt))


_SORTS: dict[str, Any] = {
    "date_found_desc": (Application.date_found.desc().nulls_last(), Application.id.desc()),
    "date_found_asc": (Application.date_found.asc().nulls_last(), Application.id.asc()),
    "date_applied_desc": (Application.date_applied.desc().nulls_last(), Application.id.desc()),
    "date_applied_asc": (Application.date_applied.asc().nulls_last(), Application.id.asc()),
    "updated_desc": (Application.updated_at.desc(), Application.id.desc()),
    "company_asc": (func.lower(Application.company).asc(), Application.id.asc()),
}


def list_applications(
    session: Session,
    *,
    search: str | None = None,
    statuses: list[str] | None = None,
    sort: SortKey = "date_found_desc",
) -> list[Application]:
    stmt = select(Application)
    if search and search.strip():
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Application.company).like(like),
                func.lower(Application.job_title).like(like),
                func.lower(func.coalesce(Application.location, "")).like(like),
                func.lower(func.coalesce(Application.notes, "")).like(like),
                func.lower(func.coalesce(Application.contact_person, "")).like(like),
            )
        )
    if statuses:
        stmt = stmt.where(Application.status.in_([parse_status(s).value for s in statuses]))
    stmt = stmt.order_by(*_SORTS[sort])
    return list(session.scalars(stmt))
