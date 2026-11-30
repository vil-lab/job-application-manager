"""UI smoke tests with NiceGUI's simulated user (no browser needed)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_simulation import user_simulation
from sqlalchemy import select

from jobapp.app_context import AppContext, bootstrap
from jobapp.config import Settings
from jobapp.db.models import Application, LetterVersion
from jobapp.services.demo_seed import seed_demo
from jobapp.ui.app import active_nav, build_root
from tests.conftest import posting_text


@pytest.fixture
def ctx(tmp_path: Path) -> AppContext:
    context = bootstrap(tmp_path / "data", settings=Settings(_env_file=None))  # type: ignore[call-arg]
    with context.db.session() as s:
        seed_demo(s, today=date.today())
    return context


@pytest.fixture
async def user(ctx: AppContext) -> AsyncIterator[User]:
    async with user_simulation(root=build_root(ctx)) as u:
        yield u
    ctx.db.dispose()


async def test_dashboard_shows_counts_and_local_badge(user: User) -> None:
    await user.open("/")
    await user.should_see("Dashboard")
    await user.should_see("Response rate")
    assert user.find(marker="stat-total").elements.pop().text == "12"
    await user.should_see("Local: Template (no AI)")


async def test_applications_list_and_search(user: User) -> None:
    await user.open("/applications")
    await user.should_see(marker="applications-table")
    table = user.find(marker="applications-table").elements.pop()
    assert "Acme Freight" in {r["company"] for r in table.rows}
    user.find(marker="search").type("Globex")
    await user.should_see("1 application(s)")
    table = user.find(marker="applications-table").elements.pop()
    assert [r["company"] for r in table.rows] == ["Globex Retail"]


async def test_every_page_renders(user: User, ctx: AppContext) -> None:
    with ctx.db.session() as s:
        app_id = s.scalars(
            select(Application.id).where(Application.company == "Acme Freight")
        ).one()
    for path, text in [
        ("/profile", "Alex Morgan"),
        ("/settings", "Language model provider"),
        ("/applications/new", "Extract fields"),
        (f"/applications/{app_id}", "Change status"),
        ("/applications/99999", "Application not found"),
    ]:
        await user.open(path)
        await user.should_see(text)
    await user.open(f"/applications/{app_id}")
    user.find("Letter").click()
    await user.should_see(marker="gap-report")
    await user.should_see(marker="validation")


async def test_new_application_extract_and_save(user: User, ctx: AppContext) -> None:
    await user.open("/applications/new")
    user.find(marker="posting-text").type(posting_text("globex_data_engineer_no_letter.txt"))
    user.find(marker="extract").click()
    await user.should_see(marker="no-letter-banner")
    assert user.find(marker="company").elements.pop().value == "Globex Retail"
    user.find(marker="save").click()
    await user.should_see("Possible duplicate")
    user.find("Continue").click()
    await user.should_see(marker="detail-title")
    with ctx.db.session() as s:
        assert len(s.scalars(select(Application)).all()) == 13


async def test_status_change_from_detail(user: User, ctx: AppContext) -> None:
    with ctx.db.session() as s:
        app = s.scalars(select(Application).where(Application.status == "In progress")).first()
        assert app is not None
        app_id = app.id
    await user.open(f"/applications/{app_id}")
    user.find(marker="status-select").elements.pop().value = "Applied"
    user.find(marker="change-status").click()
    await user.should_see("Status changed to Applied.")
    with ctx.db.session() as s:
        assert s.get_one(Application, app_id).status == "Applied"


async def test_generate_template_letter_creates_version(user: User, ctx: AppContext) -> None:
    with ctx.db.session() as s:
        app = s.scalars(select(Application).where(Application.company == "Acme Freight")).one()
        app_id, before = app.id, len(app.letters)
    await user.open(f"/applications/{app_id}")
    user.find(marker="generate-template").click()
    await user.should_see("Saved as version")
    with ctx.db.session() as s:
        versions = s.scalars(
            select(LetterVersion).where(LetterVersion.application_id == app_id)
        ).all()
    assert len(versions) == before + 1
    assert versions[-1].origin == "template"


async def test_profile_tabs_render(user: User) -> None:
    await user.open("/profile")
    user.find("Experience").click()
    await user.should_see("Northwind Logistics")
    user.find("Import / export (YAML)").click()
    await user.should_see(marker="yaml-editor")


async def test_references_tab_lists_and_copies(user: User) -> None:
    await user.open("/profile")
    user.find("References").click()
    await user.should_see("Jordan Example")
    await user.should_see("Engineering Manager")
    user.find(marker="copy-reference").click()
    await user.should_see("Reference copied.")


def test_ui_module_imports_without_side_effects() -> None:
    assert callable(build_root)
    assert ui is not None


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/", "/"),
        ("/applications", "/applications"),
        ("/applications/7", "/applications"),
        ("/applications?x=1", "/applications"),
        ("/applications/new", None),
        ("/profile", "/profile"),
        ("/settings/", "/settings"),
        ("/unknown", None),
    ],
)
def test_active_nav_highlights_the_section_of_a_route(path: str, expected: str | None) -> None:
    assert active_nav(path) == expected
