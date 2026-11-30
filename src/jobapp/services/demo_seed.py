"""Fictional demo data: example profile, applications across all statuses, letters."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobapp.db.models import Application
from jobapp.domain.schemas import GenerationOptions
from jobapp.generation.pipeline import generate_letter
from jobapp.paths import examples_dir
from jobapp.posting.parser import parse_posting
from jobapp.services import application_service as apps
from jobapp.services import letter_service, profile_service
from jobapp.services.application_service import ApplicationInput

# (company, title, days ago found, status path with day offsets, posting file)
_DEMO: list[tuple[str, str, int, list[tuple[str, int]], str | None]] = [
    ("Acme Freight", "Senior Python Engineer", 6, [], "acme_senior_python.txt"),
    ("Globex Retail", "Data Engineer", 9, [("Applied", 1)], "globex_data_engineer_no_letter.txt"),
    ("Umbrella Cloud Services", "Platform Engineer", 12, [], "umbrella_platform_html.txt"),
    ("Initech Software", "Backend-Entwickler", 30, [("Applied", 2)], "initech_backend_de.txt"),
    ("Larkspur Analytics", "Backend Engineer", 45, [("Applied", 2), ("Interview", 12)], None),
    ("Bramblewood Systems", "Python Developer", 60,
        [("Applied", 1), ("Closed - Rejected", 20)], None),
    ("Kestrel Logistics", "Senior Backend Engineer", 70,
        [("Applied", 3), ("Interview", 15), ("Closed - Hired", 40)], None),
    ("Tidewater Software", "Data Platform Engineer", 40, [("Applied", 2)], None),
    ("Copperleaf Health", "API Engineer", 25, [("Applied", 1), ("Closed - Rejected", 9)], None),
    ("Quillfeather Labs", "Software Engineer", 18, [("Applied", 1)], None),
    ("Ironbark Data", "ETL Engineer", 80, [("Applied", 4), ("Closed - Rejected", 30)], None),
    ("Mossgate Software", "Backend Developer", 3, [], None),
]  # fmt: skip


def _at(day: date, hour: int = 10) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=UTC)


def seed_demo(session: Session, *, today: date | None = None, force: bool = False) -> int:
    """Populate an (empty) database with fictional data. Returns the number of applications."""
    today = today or date.today()
    if session.scalars(select(Application)).first() is not None and not force:
        raise RuntimeError(
            "The database already contains applications. Use --force to recreate the demo database."
        )
    examples = examples_dir()
    profile_service.import_profile_yaml(
        session, (examples / "example_profile.yaml").read_text(encoding="utf-8")
    )
    count = 0
    for company, title, ago, path, posting_file in _DEMO:
        found = today - timedelta(days=ago)
        parsed = raw = normalized = None
        if posting_file:
            raw = (examples / "postings" / posting_file).read_text(encoding="utf-8")
            result = parse_posting(raw)
            parsed, normalized = result.parsed, result.normalized.text
        app = apps.create_application(
            session,
            ApplicationInput(
                company=company,
                job_title=title,
                url=f"https://jobs.example.com/{company.lower().replace(' ', '-')}",
                location=(parsed.location if parsed else None) or "Remote",
                date_found=found,
                notes="Fictional demo entry.",
            ),
            posting=parsed,
            raw_posting=raw,
            normalized_posting=normalized,
            now=_at(found),
        )
        for status, offset in path:
            apps.change_status(session, app.id, status, now=_at(found + timedelta(days=offset)))
            if status == "Applied":
                app.date_applied = found + timedelta(days=offset)
        if posting_file in {"acme_senior_python.txt", "umbrella_platform_html.txt"}:
            doc, job = letter_service.prepare_generation(session, app.id)
            options = GenerationOptions()
            letter_service.save_generation(
                session, app.id, generate_letter(doc, job, options, today=today), options
            )
        count += 1
    session.flush()
    return count
