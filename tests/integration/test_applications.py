from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from jobapp.domain.status import ApplicationStatus, StatusTransitionError
from jobapp.services import application_service as svc
from jobapp.services import reminders, stats
from jobapp.services.application_service import ApplicationInput
from jobapp.services.csv_export import applications_to_csv, write_applications_csv

T0 = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


def _new(session: Session, company: str = "Acme", title: str = "Engineer", **kw: object) -> int:
    app = svc.create_application(
        session, ApplicationInput(company=company, job_title=title, **kw), now=T0
    )  # type: ignore[arg-type]
    return app.id


def test_create_writes_initial_history(session: Session) -> None:
    app = svc.get_application(session, _new(session))
    assert app.status == ApplicationStatus.IN_PROGRESS
    assert [(h.from_status, h.to_status) for h in app.status_history] == [(None, "In progress")]
    assert app.date_found == T0.astimezone().date()


def test_required_fields(session: Session) -> None:
    with pytest.raises(ValueError, match="required"):
        svc.create_application(session, ApplicationInput(company=" ", job_title="X"))


def test_every_change_writes_exactly_one_history_row(session: Session) -> None:
    app_id = _new(session)
    assert svc.change_status(session, app_id, "Applied", note="sent", now=T0 + timedelta(days=1))
    assert not svc.change_status(session, app_id, "Applied")
    assert svc.change_status(session, app_id, ApplicationStatus.INTERVIEW, now=T0 + timedelta(2))
    app = svc.get_application(session, app_id)
    assert [h.to_status for h in app.status_history] == ["In progress", "Applied", "Interview"]
    assert app.status_history[1].note == "sent"
    assert app.status_history[1].from_status == "In progress"
    assert app.status_changed_at == T0 + timedelta(days=2)


def test_applied_sets_date_applied_once(session: Session) -> None:
    app_id = _new(session, date_applied=date(2026, 9, 1))
    svc.change_status(session, app_id, "Applied", now=T0)
    assert svc.get_application(session, app_id).date_applied == date(2026, 9, 1)
    other = _new(session, company="Other")
    svc.change_status(session, other, "Applied", now=T0)
    assert svc.get_application(session, other).date_applied == T0.astimezone().date()


def test_closed_requires_reopen(session: Session) -> None:
    app_id = _new(session)
    svc.change_status(session, app_id, "Closed - Rejected")
    with pytest.raises(StatusTransitionError):
        svc.change_status(session, app_id, "Interview")
    assert svc.change_status(session, app_id, "Interview", reopen=True)
    assert len(svc.get_application(session, app_id).status_history) == 3


def test_search_filter_sort(session: Session) -> None:
    a = _new(session, company="Acme", title="Python dev", date_found=date(2026, 1, 1))
    b = _new(session, company="Globex", title="Data engineer", date_found=date(2026, 3, 1))
    _new(session, company="Initech", title="Backend", date_found=date(2026, 2, 1), notes="python")
    svc.change_status(session, b, "Applied")
    assert [x.company for x in svc.list_applications(session)] == ["Globex", "Initech", "Acme"]
    asc = svc.list_applications(session, sort="date_found_asc")
    assert [x.company for x in asc] == ["Acme", "Initech", "Globex"]
    assert {x.id for x in svc.list_applications(session, search="PYTHON")} == {a, a + 2}
    assert [x.id for x in svc.list_applications(session, statuses=["Applied"])] == [b]


def test_duplicates(session: Session) -> None:
    a = _new(session, url="https://jobs.example/1")
    assert [
        x.id
        for x in svc.find_duplicates(
            session, url="https://jobs.example/1", company=None, job_title=None
        )
    ] == [a]
    assert svc.find_duplicates(session, url=None, company="acme", job_title="ENGINEER")
    assert not svc.find_duplicates(
        session, url=None, company="acme", job_title="engineer", exclude_id=a
    )


def test_delete_cascades_history(session: Session) -> None:
    from sqlalchemy import select

    from jobapp.db.models import StatusHistory

    app_id = _new(session)
    svc.change_status(session, app_id, "Applied")
    svc.delete_application(session, app_id)
    assert session.scalars(select(StatusHistory)).all() == []


def test_stale_reminders(session: Session) -> None:
    app_id = _new(session)
    svc.change_status(session, app_id, "Applied", now=T0)
    _new(session, company="Not applied")
    now = T0 + timedelta(days=15)
    assert [a.id for a in reminders.stale_applications(session, 14, now)] == [app_id]
    assert reminders.stale_applications(session, 20, now) == []
    svc.mark_followed_up(session, app_id, now=T0 + timedelta(days=10))
    assert reminders.stale_applications(session, 14, now) == []
    assert reminders.stale_applications(session, 5, now)


def test_dashboard_stats(session: Session) -> None:
    today = date(2026, 10, 15)
    ids = [
        _new(session, company=f"C{i}", date_applied=today - timedelta(days=7 * i)) for i in range(4)
    ]
    _new(session, company="never applied")
    for i in ids:
        svc.change_status(session, i, "Applied")
    svc.change_status(session, ids[0], "Interview")
    svc.change_status(session, ids[0], "Closed - Hired")
    svc.change_status(session, ids[1], "Closed - Rejected")
    result = stats.dashboard_stats(session, today=today, weeks=4)
    assert result.total == 5
    assert result.counts_by_status == {
        "In progress": 1,
        "Applied": 2,
        "Interview": 0,
        "Closed - Hired": 1,
        "Closed - Rejected": 1,
    }
    assert result.ever_applied == 4
    assert result.responded == 2
    assert result.response_rate == 0.5
    assert result.rejections == 1
    assert result.interviews == 1
    assert [n for _, n in result.per_week] == [1, 1, 1, 1]
    assert result.per_week[-1][0] == "2026-W42"


def test_csv_export(session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _new(session, company="Ünïcode, Ltd", notes='multi\nline "quoted"')
    text = applications_to_csv(svc.list_applications(session))
    assert text.splitlines()[0].startswith("ID,Company,Job title,Status")
    assert '"Ünïcode, Ltd"' in text
    path = write_applications_csv(svc.list_applications(session), tmp_path / "apps.csv")
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
