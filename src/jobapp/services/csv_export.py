"""CSV export of the application list (UTF-8 with BOM so Excel opens it correctly)."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

from jobapp.db.models import Application

COLUMNS: tuple[tuple[str, str], ...] = (
    ("id", "ID"),
    ("company", "Company"),
    ("job_title", "Job title"),
    ("status", "Status"),
    ("location", "Location"),
    ("url", "URL"),
    ("date_found", "Date found"),
    ("date_applied", "Date applied"),
    ("deadline", "Deadline"),
    ("salary_expectation", "Salary expectation"),
    ("contact_person", "Contact person"),
    ("contact_email", "Contact email"),
    ("status_changed_at", "Status changed"),
    ("notes", "Notes"),
)


def _fmt(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.astimezone().strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def applications_to_csv(apps: Sequence[Application]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([label for _, label in COLUMNS])
    for app in apps:
        writer.writerow([_fmt(getattr(app, attr)) for attr, _ in COLUMNS])
    return buffer.getvalue()


def write_applications_csv(apps: Sequence[Application], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(applications_to_csv(apps), encoding="utf-8-sig", newline="")
    return path
