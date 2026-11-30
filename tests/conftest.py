from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from jobapp.db.engine import Database
from jobapp.db.models import Base, Profile
from jobapp.paths import examples_dir
from jobapp.services import profile_service

EXAMPLES = examples_dir()


@pytest.fixture(autouse=True)
def _no_real_keys(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Tests must never talk to a real provider or touch the real data dir."""
    for key in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("JOBAPP_DATA_DIR", str(tmp_path / "data"))


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database.for_file(tmp_path / "test.db")
    Base.metadata.create_all(database.engine)
    yield database
    database.dispose()


@pytest.fixture
def session(db: Database) -> Iterator[Session]:
    with db.session() as s:
        yield s


@pytest.fixture
def example_yaml() -> str:
    return (EXAMPLES / "example_profile.yaml").read_text(encoding="utf-8")


@pytest.fixture
def profile(session: Session, example_yaml: str) -> Profile:
    return profile_service.import_profile_yaml(session, example_yaml)


def posting_text(name: str) -> str:
    return (EXAMPLES / "postings" / name).read_text(encoding="utf-8")
