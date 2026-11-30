from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfReader
from sqlalchemy.orm import Session

from jobapp.db.models import Profile
from jobapp.domain.schemas import GenerationOptions, ParsedPosting
from jobapp.export.exporter import (
    FORMATS,
    export_filename,
    export_letter,
    remaining_placeholders,
    safe_filename_part,
)
from jobapp.generation.pipeline import generate_letter
from jobapp.services import application_service, letter_service
from jobapp.services.application_service import ApplicationInput
from jobapp.services.letter_service import FinalizeBlockedError, LetterNotReadyError
from tests.conftest import posting_text

LETTER = (
    "Zoë Łukasz-Müller\nKraków · zoe@example.com\n\n"
    "Dear “Hiring” Team,\n\nI improved café throughput by 30% — naïve résumé tooling.\n\n"
    "Kind regards,\nZoë"
)


@pytest.mark.parametrize("fmt", FORMATS)
def test_exports_preserve_unicode(tmp_path: Path, fmt: str) -> None:
    path = export_letter(
        LETTER, fmt, tmp_path, company="Ünïcode/Co: AB", title="Dev?", version_no=3,  # type: ignore[arg-type]
        day=date(2026, 11, 25),
    )  # fmt: skip
    assert path.name == f"2026-11-25_Ünïcode-Co-AB_Dev_v3.{fmt}"
    if fmt == "docx":
        text = "\n".join(p.text for p in Document(str(path)).paragraphs)
    elif fmt == "pdf":
        text = "".join(page.extract_text() for page in PdfReader(str(path)).pages)
    else:
        text = path.read_text(encoding="utf-8")
    for word in ("Zoë", "Łukasz-Müller", "Kraków", "café", "30%", "résumé", "“Hiring”"):
        assert word in text, (fmt, word)


def test_safe_filenames() -> None:
    assert safe_filename_part("CON") == "_CON"
    assert safe_filename_part("  ") == "untitled"
    assert safe_filename_part('a<b>c:"d"/e\\f|g?h*') == "a-b-c-d-e-f-g-h"
    assert len(export_filename("x" * 200, "y" * 200, 1, "pdf", date(2026, 1, 1))) < 100


def test_placeholder_detection() -> None:
    assert remaining_placeholders("Hi [[ADD: Kubernetes]] and [[name]]") == [
        "ADD: Kubernetes",
        "name",
    ]


def _app_with_posting(session: Session) -> int:
    from jobapp.posting.parser import parse_posting

    result = parse_posting(posting_text("acme_senior_python.txt"))
    app = application_service.create_application(
        session,
        ApplicationInput(company="Acme Freight", job_title="Senior Python Engineer"),
        posting=result.parsed,
        raw_posting=posting_text("acme_senior_python.txt"),
        normalized_posting=result.normalized.text,
    )
    return app.id


def test_generation_requires_ready_profile(session: Session) -> None:
    app_id = _app_with_posting(session)
    with pytest.raises(LetterNotReadyError):
        letter_service.prepare_generation(session, app_id)


def test_versions_are_linked_and_numbered(session: Session, profile: Profile) -> None:
    app_id = _app_with_posting(session)
    doc, job = letter_service.prepare_generation(session, app_id)
    assert [r.req_id for r in job.requirements][:2] == ["R1", "R2"]
    assert all(r.db_id for r in job.requirements)
    options = GenerationOptions()
    v1 = letter_service.save_generation(
        session, app_id, generate_letter(doc, job, options), options
    )
    assert (v1.version_no, v1.origin, v1.validation_status) == (1, "template", "passed")
    assert {g.coverage for g in v1.gap_items} == {"met", "not_covered"}
    assert all(g.requirement_id for g in v1.gap_items)

    v2 = letter_service.save_edited_version(session, app_id, v1.body_text + "\nP.S. Thanks!", v1.id)
    assert (v2.version_no, v2.origin, v2.parent_version_id) == (2, "edited", v1.id)
    assert v2.validation_status == "passed"
    assert len(v2.gap_items) == len(v1.gap_items)

    bad = v1.body_text.replace("40%", "90%")
    v3 = letter_service.save_edited_version(session, app_id, bad, v2.id)
    assert v3.validation_status == "failed"
    with pytest.raises(FinalizeBlockedError):
        letter_service.mark_final(session, v3.id)
    letter_service.mark_final(session, v3.id, acknowledge=True)
    letter_service.mark_final(session, v1.id)
    app = application_service.get_application(session, app_id)
    session.refresh(app)
    assert [v.is_final for v in app.letters] == [True, False, False]


def test_posting_corrections_replace_requirements(session: Session) -> None:
    app_id = _app_with_posting(session)
    application_service.update_posting(
        session, app_id, ParsedPosting(title="T", requirements=["Only this"], method="manual")
    )
    app = application_service.get_application(session, app_id)
    session.refresh(app)
    assert app.posting is not None
    assert [r.text for r in app.posting.requirements] == ["Only this"]
    assert app.posting.raw_text  # original text is kept


def test_demo_seed(session: Session) -> None:
    from jobapp.services.demo_seed import seed_demo
    from jobapp.services.stats import dashboard_stats

    assert seed_demo(session, today=date(2026, 11, 25)) == 12
    stats = dashboard_stats(session, today=date(2026, 11, 25))
    assert all(stats.counts_by_status[s] > 0 for s in stats.counts_by_status)
    with pytest.raises(RuntimeError):
        seed_demo(session)
