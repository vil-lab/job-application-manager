"""User-editable runtime settings stored in the ``app_setting`` table."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from jobapp.db.models import AppSetting
from jobapp.domain.timeutil import utcnow

PROVIDER_CHOICES = ("template", "ollama", "anthropic", "gemini")
CLOUD_PROVIDERS = frozenset({"anthropic", "gemini"})


@dataclass
class AppSettings:
    provider: str = "template"
    reminder_days: int = 14
    anthropic_model: str | None = None
    gemini_model: str | None = None
    ollama_model: str | None = None
    cloud_consent_at: str | None = None

    @property
    def is_cloud(self) -> bool:
        return self.provider in CLOUD_PROVIDERS

    @property
    def has_cloud_consent(self) -> bool:
        return self.cloud_consent_at is not None


_KEY = "app_settings"


def load_settings(session: Session) -> AppSettings:
    row = session.get(AppSetting, _KEY)
    data: dict[str, Any] = dict(row.value) if row else {}
    known = {f.name for f in fields(AppSettings)}
    settings = AppSettings(**{k: v for k, v in data.items() if k in known})
    if settings.provider not in PROVIDER_CHOICES:
        settings.provider = "template"
    settings.reminder_days = max(1, int(settings.reminder_days))
    return settings


def save_settings(session: Session, settings: AppSettings) -> None:
    if settings.provider not in PROVIDER_CHOICES:
        raise ValueError(f"Unknown provider {settings.provider!r}")
    if settings.reminder_days < 1:
        raise ValueError("Reminder days must be at least 1")
    row = session.get(AppSetting, _KEY)
    if row is None:
        session.add(AppSetting(key=_KEY, value=asdict(settings)))
    else:
        row.value = asdict(settings)
    session.flush()


def give_cloud_consent(session: Session, now: datetime | None = None) -> AppSettings:
    settings = load_settings(session)
    settings.cloud_consent_at = (now or utcnow()).isoformat()
    save_settings(session, settings)
    return settings
