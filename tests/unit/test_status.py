from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from jobapp.domain.status import (
    ALL_STATUS_VALUES,
    ApplicationStatus,
    StatusTransitionError,
    check_transition,
)

statuses = st.sampled_from(list(ApplicationStatus))


def test_exactly_the_five_required_status_values() -> None:
    assert ALL_STATUS_VALUES == (
        "In progress",
        "Applied",
        "Interview",
        "Closed - Hired",
        "Closed - Rejected",
    )


@given(statuses)
def test_same_status_is_a_noop(status: ApplicationStatus) -> None:
    assert check_transition(status, status) is False


@given(statuses, statuses)
def test_open_statuses_can_move_anywhere(cur: ApplicationStatus, tgt: ApplicationStatus) -> None:
    if cur.is_closed or cur == tgt:
        return
    assert check_transition(cur, tgt) is True


@given(statuses, statuses)
def test_leaving_closed_requires_reopen(cur: ApplicationStatus, tgt: ApplicationStatus) -> None:
    if not cur.is_closed or cur == tgt:
        return
    with pytest.raises(StatusTransitionError):
        check_transition(cur, tgt)
    assert check_transition(cur, tgt, reopen=True) is True


def test_unknown_status_rejected() -> None:
    with pytest.raises(StatusTransitionError, match="Unknown status"):
        check_transition("Applied", "Ghosted")
