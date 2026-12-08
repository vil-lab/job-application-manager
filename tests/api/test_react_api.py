"""Integration coverage for the React frontend's local HTTP contract."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jobapp.api.app import create_app
from jobapp.app_context import bootstrap
from jobapp.config import Settings
from jobapp.services.demo_seed import seed_demo


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    ctx = bootstrap(tmp_path / "data", settings=Settings(_env_file=None))  # type: ignore[call-arg]
    with ctx.db.session() as session:
        seed_demo(session, today=date.today())
    with TestClient(create_app(ctx)) as test_client:
        yield test_client


def test_meta_dashboard_and_spa_are_served(client: TestClient) -> None:
    meta = client.get("/api/meta")
    assert meta.status_code == 200
    assert meta.json()["privacy_label"] == "Local: Template (no AI)"

    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["total"] == 12

    page = client.get("/applications")
    assert page.status_code == 200
    assert '<div id="root"></div>' in page.text


def test_application_crud_and_status_flow(client: TestClient) -> None:
    listed = client.get("/api/applications")
    assert listed.status_code == 200
    app_id = listed.json()[0]["id"]

    detail = client.get(f"/api/applications/{app_id}")
    assert detail.status_code == 200
    assert detail.json()["status_history"]

    updated = client.put(
        f"/api/applications/{app_id}",
        json={
            **{
                key: detail.json()[key]
                for key in (
                    "company",
                    "job_title",
                    "url",
                    "location",
                    "date_found",
                    "date_applied",
                    "deadline",
                    "salary_expectation",
                    "contact_person",
                    "contact_email",
                    "notes",
                )
            },
            "notes": "Updated from React",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["notes"] == "Updated from React"

    created = client.post(
        "/api/applications",
        json={
            "application": {"company": "React Corp", "job_title": "Frontend Engineer"},
            "posting": None,
            "allow_duplicate": False,
        },
    )
    assert created.status_code == 201
    new_id = created.json()["id"]
    assert created.json()["status"] == "In progress"

    changed = client.post(
        f"/api/applications/{new_id}/status",
        json={"status": "Applied", "note": "Sent application"},
    )
    assert changed.status_code == 200
    assert changed.json()["status"] == "Applied"
    assert client.delete(f"/api/applications/{new_id}").status_code == 204
    assert client.get(f"/api/applications/{new_id}").status_code == 404


def test_profile_and_settings_round_trip(client: TestClient) -> None:
    profile = client.get("/api/profile")
    assert profile.status_code == 200
    assert profile.json()["contact"]["full_name"] == "Alex Morgan"

    yaml_response = client.get("/api/profile/yaml")
    assert yaml_response.status_code == 200
    assert "contact:" in yaml_response.text

    added = client.post(
        "/api/profile/references",
        json={
            "name": "React Reference",
            "job_title": "CTO",
            "company": "API Inc",
            "email": None,
            "phone": None,
            "relation": "Former manager",
        },
    )
    assert added.status_code == 200
    assert any(item["name"] == "React Reference" for item in added.json()["references"])

    settings = client.get("/api/settings")
    assert settings.status_code == 200
    updated = client.put(
        "/api/settings",
        json={
            "provider": "template",
            "reminder_days": 21,
            "anthropic_model": None,
            "gemini_model": None,
            "ollama_model": None,
            "cloud_consent_confirmed": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["reminder_days"] == 21

    availability = client.post(
        "/api/settings/availability/template",
        json={
            "anthropic_model": "claude-test",
            "gemini_model": "gemini-test",
            "ollama_model": "local-test",
        },
    )
    assert availability.status_code == 200
    assert availability.json()["ok"] is True


def test_template_letter_edit_and_finalize(client: TestClient) -> None:
    apps = client.get("/api/applications?statuses=In+progress").json()
    app_id = apps[0]["id"]
    letters_before = client.get(f"/api/applications/{app_id}/letters").json()

    generated = client.post(
        f"/api/applications/{app_id}/letters",
        json={
            "options": {
                "tone": "professional",
                "length": "standard",
                "language": "en",
                "mode": "letter",
                "gap_handling": "honest_sentence",
            },
            "use_template": True,
            "cloud_confirmed": False,
        },
    )
    assert generated.status_code == 200
    version = generated.json()["version"]
    assert version["version_no"] == len(letters_before["versions"]) + 1

    edited = client.post(
        f"/api/applications/{app_id}/letters/{version['id']}/edit",
        json={"body": version["body_text"] + "\nA carefully reviewed local edit."},
    )
    assert edited.status_code == 200
    edited_version = edited.json()["version"]
    finalized = client.post(
        f"/api/applications/{app_id}/letters/{edited_version['id']}/finalize",
        json={"acknowledge": True},
    )
    assert finalized.status_code == 200
    assert finalized.json()["version"]["is_final"] is True


def test_cloud_extraction_requires_per_request_confirmation(client: TestClient) -> None:
    settings = client.put(
        "/api/settings",
        json={
            "provider": "anthropic",
            "reminder_days": 14,
            "anthropic_model": None,
            "gemini_model": None,
            "ollama_model": None,
            "cloud_consent_confirmed": True,
        },
    )
    assert settings.status_code == 200
    response = client.post(
        "/api/postings/extract",
        json={"text": "A backend role at a cloud company.", "cloud_confirmed": False},
    )
    assert response.status_code == 409
