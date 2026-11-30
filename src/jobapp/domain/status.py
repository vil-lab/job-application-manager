"""Application status values and transition rules (pure, no I/O)."""

from __future__ import annotations

from enum import StrEnum


class ApplicationStatus(StrEnum):
    IN_PROGRESS = "In progress"
    APPLIED = "Applied"
    INTERVIEW = "Interview"
    CLOSED_HIRED = "Closed - Hired"
    CLOSED_REJECTED = "Closed - Rejected"

    @property
    def is_closed(self) -> bool:
        return self in CLOSED_STATUSES


CLOSED_STATUSES: frozenset[ApplicationStatus] = frozenset(
    {ApplicationStatus.CLOSED_HIRED, ApplicationStatus.CLOSED_REJECTED}
)
INITIAL_STATUS = ApplicationStatus.IN_PROGRESS
ALL_STATUS_VALUES: tuple[str, ...] = tuple(s.value for s in ApplicationStatus)


class StatusTransitionError(ValueError):
    """Raised when a status change is not allowed."""


def parse_status(value: str | ApplicationStatus) -> ApplicationStatus:
    try:
        return ApplicationStatus(value)
    except ValueError as exc:
        allowed = ", ".join(ALL_STATUS_VALUES)
        raise StatusTransitionError(f"Unknown status {value!r}. Allowed: {allowed}") from exc


def check_transition(
    current: ApplicationStatus | str,
    target: ApplicationStatus | str,
    *,
    reopen: bool = False,
) -> bool:
    """Validate a transition.

    Returns ``False`` when the change is a no-op (same status), ``True`` when the
    change should be applied, and raises :class:`StatusTransitionError` otherwise.
    Any open status may move to any other status (corrections are allowed);
    leaving a closed status requires ``reopen=True``.
    """
    cur = parse_status(current)
    tgt = parse_status(target)
    if cur == tgt:
        return False
    if cur.is_closed and not reopen:
        raise StatusTransitionError(
            f"Application is closed ({cur.value}); confirm re-opening to change it to {tgt.value}."
        )
    return True
