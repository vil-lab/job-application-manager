from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from jobapp.db.engine import Database
from jobapp.db.models import Achievement, Application, Profile, Tag
from jobapp.domain.schemas import AchievementDoc, ExperienceDoc
from jobapp.domain.timeutil import format_date, format_partial_date, parse_date
from jobapp.services import profile_service
from jobapp.services.profile_service import ProfileImportError


def test_yaml_roundtrip_is_lossless(session: Session, example_yaml: str) -> None:
    original = profile_service.parse_profile_yaml(example_yaml)
    profile_service.import_profile(session, original)
    exported = profile_service.export_profile_yaml(session)
    assert profile_service.parse_profile_yaml(exported) == original


def test_import_replaces_existing_profile(session: Session, example_yaml: str) -> None:
    profile_service.import_profile_yaml(session, example_yaml)
    profile_service.import_profile_yaml(session, example_yaml)
    assert len(session.scalars(select(Profile)).all()) == 1
    assert len(session.scalars(select(Achievement)).all()) == 9


def test_achievements_are_tagged_records(profile: Profile) -> None:
    latency = next(a for a in profile.achievements if "latency" in a.text)
    assert latency.experience is not None
    assert latency.experience.company == "Northwind Logistics"
    assert {"performance", "redis", "postgresql"} <= set(latency.tag_names)


def test_tags_are_normalized_and_shared(session: Session) -> None:
    profile_service.get_or_create_profile(session, "Test")
    a = profile_service.save_achievement(session, AchievementDoc(text="Did X", tags=["CI CD"]))
    b = profile_service.save_achievement(session, AchievementDoc(text="Did Y", tags=["ci-cd"]))
    assert session.get_one(Achievement, a).tag_names == ["ci-cd"]
    assert session.get_one(Achievement, b).tag_names == ["ci-cd"]
    assert len(session.scalars(select(Tag)).all()) == 1


def test_invalid_yaml_reports_line_numbers() -> None:
    text = (
        "contact:\n  full_name: A\nexperience:\n  - company: X\n    role: Dev\n    start: 2020-13\n"
    )
    with pytest.raises(ProfileImportError) as err:
        profile_service.parse_profile_yaml(text)
    assert any(e.startswith("line 6:") and "experience.0.start" in e for e in err.value.errors)


def test_yaml_syntax_error_is_reported() -> None:
    with pytest.raises(ProfileImportError, match="line"):
        profile_service.parse_profile_yaml("contact: [unclosed\n")


def test_end_before_start_rejected() -> None:
    with pytest.raises(ValueError, match="before start"):
        ExperienceDoc(company="X", role="Y", start="2022-01", end="2021-01")


@pytest.mark.parametrize(
    ("text", "iso"),
    [
        ("05/03/2021", "2021-03-05"),
        ("5.3.2021", "2021-03-05"),
        ("03/2021", "2021-03"),
        ("2021", "2021"),
        ("2021-03-05", "2021-03-05"),
    ],
)
def test_profile_dates_accept_day_month_year(text: str, iso: str) -> None:
    exp = ExperienceDoc(company="X", role="Y", start=text, end=text)
    assert (exp.start, exp.end) == (iso, iso)
    assert format_partial_date(iso) == "/".join(reversed(iso.split("-")))


def test_profile_date_validation() -> None:
    with pytest.raises(ValueError, match="not a valid date"):
        ExperienceDoc(company="X", role="Y", start="31/02/2021")
    # same month at different precision is not "end before start"
    assert ExperienceDoc(company="X", role="Y", start="15/03/2021", end="03/2021").end == "2021-03"


def test_application_dates_use_day_month_year() -> None:
    assert format_date(date(2026, 3, 5)) == "05/03/2026"
    assert parse_date("05/03/2026") == date(2026, 3, 5)
    assert parse_date("2026-03-05") == date(2026, 3, 5)
    assert parse_date("03/2026") is None
    assert parse_date("32/01/2026") is None


def test_deleting_experience_deletes_its_achievements(session: Session, profile: Profile) -> None:
    exp = profile.experiences[1]
    count = len(exp.achievements)
    total = len(session.scalars(select(Achievement)).all())
    profile_service.delete_item(session, "experience", exp.id)
    assert len(session.scalars(select(Achievement)).all()) == total - count


def test_achievement_cannot_have_two_parents(session: Session, profile: Profile) -> None:
    ach = profile.achievements[0]
    ach.project_id = profile.projects[0].id
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_status_check_constraint(session: Session) -> None:
    session.add(Application(company="A", job_title="B", status="Ghosted"))
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_readiness(profile: Profile) -> None:
    assert profile_service.readiness_problems(profile) == []
    assert profile_service.readiness_problems(None)


def test_migrations_match_models_and_downgrade(tmp_path: Path) -> None:
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    from jobapp.db.models import Base

    database = Database.for_file(tmp_path / "migrated.db")
    assert database.migrate() is None
    with database.engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
    assert "application" in inspect(database.engine).get_table_names()
    database.downgrade("base")
    assert "application" not in inspect(database.engine).get_table_names()
    database.dispose()


def test_backup_and_migrate_on_up_to_date_db(tmp_path: Path, example_yaml: str) -> None:
    database = Database.for_file(tmp_path / "jobapp.db")
    database.migrate()
    with database.session() as s:
        profile_service.import_profile_yaml(s, example_yaml)
    assert database.migrate(backup_dir=tmp_path / "backups") is None  # already at head

    backup = database.backup(tmp_path / "backups")
    assert backup is not None and backup.exists()
    copy = Database.for_file(backup)
    with copy.session() as s:
        assert profile_service.get_profile(s) is not None
    copy.dispose()
    database.dispose()


def test_crud_helpers(session: Session) -> None:
    from jobapp.db.models import Skill, WorkExperience
    from jobapp.domain.schemas import (
        ContactDoc,
        EducationDoc,
        LanguageDoc,
        PreferencesDoc,
        ProjectDoc,
        SkillDoc,
        Tone,
    )

    profile_service.save_contact(session, ContactDoc(full_name="Sam Doe"), "Summary")
    exp_id = profile_service.save_experience(
        session, ExperienceDoc(company="X", role="Dev", start="2020-01")
    )
    profile_service.save_experience(
        session, ExperienceDoc(company="Y", role="Dev", start="2020-01"), exp_id
    )
    proj_id = profile_service.save_project(session, ProjectDoc(name="P"))
    profile_service.save_achievement(
        session, AchievementDoc(text="Shipped it"), experience_id=exp_id
    )
    profile_service.save_achievement(session, AchievementDoc(text="Built P"), project_id=proj_id)
    with pytest.raises(ValueError, match="not both"):
        profile_service.save_achievement(
            session, AchievementDoc(text="Zzz"), experience_id=exp_id, project_id=proj_id
        )
    skill_id = profile_service.save_skill(
        session, SkillDoc(name="Kubernetes", aliases=["k8s", "K8S", " "])
    )
    profile_service.save_education(session, EducationDoc(institution="Uni"))
    profile_service.save_language(session, LanguageDoc(language="English", proficiency="C2"))
    profile_service.save_preferences(session, PreferencesDoc(tone=Tone.WARM))
    session.expire_all()
    profile = profile_service.get_profile(session)
    assert profile is not None and profile.full_name == "Sam Doe"
    assert session.get_one(WorkExperience, exp_id).company == "Y"
    assert session.get_one(Skill, skill_id).alias_names == ["k8s"]
    assert profile.preferences is not None and profile.preferences.default_tone == "warm"
    assert len(profile.achievements) == 2 and len(profile.education) == 1
    for kind, model_id in (("skill", skill_id), ("project", proj_id)):
        profile_service.delete_item(session, kind, model_id)
    session.expire_all()
    profile = profile_service.get_profile(session)
    assert profile is not None
    assert not profile.skills and len(profile.achievements) == 1


def test_reference_crud_and_copy_text(session: Session) -> None:
    from jobapp.domain.schemas import ReferenceDoc

    ref_id = profile_service.save_reference(
        session, ReferenceDoc(name=" Ann Lee ", job_title="CTO", email="ann@example.com")
    )
    profile_service.save_reference(
        session,
        ReferenceDoc(name="Ann Lee", job_title="CTO", company="Acme", relation="Former manager"),
        ref_id,
    )
    second = profile_service.save_reference(session, ReferenceDoc(name="Bo"))
    session.expire_all()
    profile = profile_service.get_profile(session)
    assert profile is not None
    assert [r.name for r in profile.references] == ["Ann Lee", "Bo"]
    doc = profile_service.reference_doc(profile.references[0])
    assert doc.email is None  # the edit replaced every field
    assert doc.as_text() == "Ann Lee\nCTO, Acme\nRelationship: Former manager"
    profile_service.delete_item(session, "reference", second)
    session.expire_all()
    profile = profile_service.get_profile(session)
    assert profile is not None and len(profile.references) == 1


def test_references_never_become_letter_facts(profile: Profile) -> None:
    from jobapp.generation.fact_pack import build_facts

    assert profile.references, "the example profile should include a reference"
    facts = build_facts(profile_service.profile_to_doc(profile)).facts
    ref = profile.references[0]
    for fact in facts:
        assert ref.name not in fact.text and (ref.email or "") not in fact.text


def test_settings_roundtrip_and_cloud_consent(session: Session) -> None:
    from jobapp.services.settings_service import (
        AppSettings,
        give_cloud_consent,
        load_settings,
        save_settings,
    )

    assert load_settings(session) == AppSettings()
    save_settings(session, AppSettings(provider="anthropic", reminder_days=7))
    loaded = load_settings(session)
    assert loaded.is_cloud and not loaded.has_cloud_consent and loaded.reminder_days == 7
    assert give_cloud_consent(session).has_cloud_consent
    with pytest.raises(ValueError):
        save_settings(session, AppSettings(provider="openai"))
    with pytest.raises(ValueError):
        save_settings(session, AppSettings(reminder_days=0))


def test_default_data_dir_is_outside_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    from jobapp.paths import default_data_dir

    repo_root = Path(__file__).resolve().parents[2]
    assert not default_data_dir().resolve().is_relative_to(repo_root)
