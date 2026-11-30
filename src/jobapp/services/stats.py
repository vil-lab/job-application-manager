"""Dashboard metrics."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from jobapp.db.models import Application
from jobapp.domain.status import ApplicationStatus

RESPONSE_STATUSES = frozenset(
    {
        ApplicationStatus.INTERVIEW.value,
        ApplicationStatus.CLOSED_HIRED.value,
        ApplicationStatus.CLOSED_REJECTED.value,
    }
)


@dataclass
class DashboardStats:
    total: int
    counts_by_status: dict[str, int]
    per_week: list[tuple[str, int]]
    ever_applied: int
    responded: int
    interviews: int
    rejections: int
    response_rate: float | None
    rejection_rate: float | None
    weeks: int = field(default=12)


def _reached(app: Application) -> set[str]:
    reached = {h.to_status for h in app.status_history}
    reached.add(app.status)
    return reached


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def week_label(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def compute_stats(apps: Sequence[Application], today: date, weeks: int = 12) -> DashboardStats:
    counts = {s.value: 0 for s in ApplicationStatus}
    counts.update(Counter(a.status for a in apps))

    ever_applied = 0
    responded = 0
    interviews = 0
    for app in apps:
        reached = _reached(app)
        applied = ApplicationStatus.APPLIED.value in reached or app.date_applied is not None
        if applied:
            ever_applied += 1
            if reached & RESPONSE_STATUSES:
                responded += 1
        if ApplicationStatus.INTERVIEW.value in reached:
            interviews += 1

    current_week = week_start(today)
    buckets = {current_week - timedelta(weeks=i): 0 for i in range(weeks - 1, -1, -1)}
    for app in apps:
        if app.date_applied is None:
            continue
        ws = week_start(app.date_applied)
        if ws in buckets:
            buckets[ws] += 1
    per_week = [(week_label(ws), n) for ws, n in buckets.items()]

    rejections = counts[ApplicationStatus.CLOSED_REJECTED.value]
    return DashboardStats(
        total=len(apps),
        counts_by_status=counts,
        per_week=per_week,
        ever_applied=ever_applied,
        responded=responded,
        interviews=interviews,
        rejections=rejections,
        response_rate=(responded / ever_applied) if ever_applied else None,
        rejection_rate=(rejections / ever_applied) if ever_applied else None,
        weeks=weeks,
    )


def dashboard_stats(session: Session, today: date | None = None, weeks: int = 12) -> DashboardStats:
    apps = list(
        session.scalars(select(Application).options(selectinload(Application.status_history)))
    )
    return compute_stats(apps, today or date.today(), weeks)
