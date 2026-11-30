"""Follow-up reminders for applications stuck in "Applied"."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobapp.db.models import Application
from jobapp.domain.status import ApplicationStatus
from jobapp.domain.timeutil import as_utc, utcnow

DEFAULT_REMINDER_DAYS = 14


def last_activity(app: Application) -> datetime:
    times = [as_utc(app.status_changed_at)]
    if app.last_follow_up_at is not None:
        times.append(as_utc(app.last_follow_up_at))
    return max(times)


def days_since_activity(app: Application, now: datetime | None = None) -> int:
    now = as_utc(now or utcnow())
    return (now - last_activity(app)).days


def is_stale(app: Application, days: int, now: datetime | None = None) -> bool:
    if app.status != ApplicationStatus.APPLIED.value:
        return False
    now = as_utc(now or utcnow())
    return now - last_activity(app) >= timedelta(days=days)


def stale_applications(
    session: Session, days: int = DEFAULT_REMINDER_DAYS, now: datetime | None = None
) -> list[Application]:
    apps = session.scalars(
        select(Application).where(Application.status == ApplicationStatus.APPLIED.value)
    )
    stale = [a for a in apps if is_stale(a, days, now)]
    return sorted(stale, key=last_activity)
