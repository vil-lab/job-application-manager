"""Small shared UI helpers."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from nicegui import ui

from jobapp.app_context import AppContext
from jobapp.domain.status import ApplicationStatus
from jobapp.domain.timeutil import DATE_FORMAT, format_date
from jobapp.domain.timeutil import parse_date as parse_date
from jobapp.llm.registry import PROVIDERS
from jobapp.services.settings_service import AppSettings, load_settings

fmt_date = format_date

# Soft tones defined in jobapp.ui.theme.TONES
STATUS_TONES = {
    ApplicationStatus.IN_PROGRESS.value: "slate",
    ApplicationStatus.APPLIED.value: "sky",
    ApplicationStatus.INTERVIEW.value: "violet",
    ApplicationStatus.CLOSED_HIRED.value: "mint",
    ApplicationStatus.CLOSED_REJECTED.value: "rose",
}
STATUS_ICONS = {
    ApplicationStatus.IN_PROGRESS.value: "sym_r_edit_note",
    ApplicationStatus.APPLIED.value: "sym_r_send",
    ApplicationStatus.INTERVIEW.value: "sym_r_forum",
    ApplicationStatus.CLOSED_HIRED.value: "sym_r_celebration",
    ApplicationStatus.CLOSED_REJECTED.value: "sym_r_do_not_disturb_on",
}
COVERAGE_TONES = {"met": "mint", "partial": "amber", "not_covered": "rose"}
COVERAGE_LABELS = {"met": "Met", "partial": "Partly met", "not_covered": "Not covered"}


def pill(
    text: str, tone: str = "slate", *, icon: str | None = None, dot: bool = True
) -> ui.element:
    """Small rounded status label. With an icon the leading dot is replaced by the icon."""
    if icon is None:
        return ui.label(text).classes(f"pill tone-{tone}" + ("" if dot else " no-dot"))
    with ui.element("div").classes(f"pill no-dot tone-{tone}") as element:
        ui.icon(icon)
        ui.label(text)
    return element


def status_badge(status: str) -> ui.label:
    return ui.label(status).classes(f"pill tone-{STATUS_TONES.get(status, 'slate')}")


def date_input(label: str, value: date | None = None) -> ui.date_input:
    """Date field with picker; typed and shown as DD/MM/YYYY."""
    field = ui.date_input(label, value=fmt_date(value), placeholder=DATE_FORMAT)
    field.props('mask="##/##/####"')
    field.picker.props(f'mask="{DATE_FORMAT}"')
    return field


def blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def current_settings(ctx: AppContext) -> AppSettings:
    with ctx.db.session() as s:
        return load_settings(s)


def provider_badge(ctx: AppContext) -> None:
    settings = current_settings(ctx)
    info = PROVIDERS[settings.provider]
    if info.is_local:
        icon, tone, text = "sym_r_lock", "mint", f"Local: {info.label}"
        tip = "Nothing leaves this computer."
    else:
        icon, tone, text = "sym_r_cloud", "amber", f"Cloud: {info.label}"
        tip = "Postings and selected profile facts are sent to this provider when you generate."
    with ui.link(target="/settings"):
        badge = pill(text, tone, icon=icon).mark("privacy-badge")
        with badge:
            ui.tooltip(tip)


async def confirm(
    title: str, message: str, ok: str = "Continue", cancel: str = "Cancel", danger: bool = False
) -> bool:
    with ui.dialog() as dialog, ui.card().classes("w-[30rem] max-w-full"):
        with ui.row().classes("items-center gap-3 no-wrap"):
            with ui.element("div").classes(f"icon-tile tone-{'rose' if danger else 'primary'}"):
                ui.icon("sym_r_warning" if danger else "sym_r_help")
            ui.label(title).classes("card-title text-base")
        ui.markdown(message).classes("muted")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button(cancel, on_click=lambda: dialog.submit(False)).props("flat color=grey-5")
            ui.button(ok, on_click=lambda: dialog.submit(True)).props(
                "color=negative" if danger else "color=primary"
            )
    result = await dialog
    dialog.clear()
    return bool(result)


CLOUD_WARNING = (
    "**{label}** is a cloud service. Generating will send the job posting and the selected "
    "facts from your profile (no contact details) to the provider, under their terms and "
    "retention policy. Switch to Ollama or the template mode in Settings to keep everything "
    "local."
)


async def confirm_cloud(ctx: AppContext, action: str) -> bool:
    """Ask before anything is sent to a cloud provider. Returns True when allowed."""
    settings = current_settings(ctx)
    info = PROVIDERS[settings.provider]
    if info.is_local:
        return True
    return await confirm(
        f"Send data to {info.label}?",
        CLOUD_WARNING.format(label=info.label) + f"\n\nAction: {action}.",
        ok="Send to cloud",
    )


def page_header(title: str, subtitle: str | None = None) -> ui.row:
    """Page title with an optional subtitle. Returns the right-aligned actions row."""
    with ui.row().classes("w-full items-end justify-between gap-4"):
        with ui.column().classes("gap-1"):
            ui.label(title).classes("page-title")
            if subtitle:
                ui.label(subtitle).classes("page-subtitle")
        actions = ui.row().classes("items-center gap-2")
    return actions


def section(title: str, subtitle: str | None = None) -> None:
    page_header(title, subtitle)


def card_header(
    title: str, icon: str | None = None, subtitle: str | None = None, tone: str = "primary"
) -> ui.row:
    """Card heading with an icon tile. Returns the right-aligned actions row."""
    with ui.row().classes("w-full items-center justify-between no-wrap gap-3"):
        with ui.row().classes("items-center gap-3 no-wrap"):
            if icon:
                with ui.element("div").classes(f"icon-tile tone-{tone}"):
                    ui.icon(icon)
            with ui.column().classes("gap-0"):
                ui.label(title).classes("card-title")
                if subtitle:
                    ui.label(subtitle).classes("card-subtitle")
        actions = ui.row().classes("items-center gap-1 no-wrap")
    return actions


def callout(title: str | None = None, kind: str = "warning", icon: str | None = None) -> ui.column:
    """Soft tinted notice. Returns the body column so callers can add content."""
    default_icon = {"warning": "sym_r_error", "info": "sym_r_info", "danger": "sym_r_report"}
    with ui.element("div").classes(f"callout callout-{kind}"):
        ui.icon(icon or default_icon.get(kind, "sym_r_info"))
        body = ui.column().classes("gap-1 grow")
        with body:
            if title:
                ui.label(title).classes("font-semibold")
    return body


def icon_button(
    icon: str, on_click: Callable[..., Any], tip: str, *, danger: bool = False
) -> ui.button:
    button = ui.button(icon=icon, on_click=on_click, color=None).props("flat round dense size=sm")
    button.classes("icon-btn" + (" danger" if danger else ""))
    with button:
        ui.tooltip(tip)
    return button


def empty_state(
    text: str,
    action_label: str | None = None,
    target: str | None = None,
    icon: str = "sym_r_inbox",
    hint: str | None = None,
) -> None:
    with ui.card().classes("w-full items-center py-14 gap-3"):
        with (
            ui.element("div")
            .classes("icon-tile tone-primary")
            .style("width:56px;height:56px;border-radius:16px")
        ):
            ui.icon(icon).style("font-size:28px")
        ui.label(text).classes("card-title text-base")
        if hint:
            ui.label(hint).classes("muted text-sm text-center max-w-md")
        if action_label and target:
            ui.button(
                action_label, icon="sym_r_add", on_click=lambda: ui.navigate.to(target)
            ).classes("mt-2")


def notify_error(message: str) -> None:
    ui.notify(message, type="negative", multi_line=True, close_button=True, timeout=10000)


def on_error(fn: Callable[[], None]) -> Callable[[], None]:
    def wrapper() -> None:
        try:
            fn()
        except Exception as exc:  # shown to the user instead of crashing the page
            notify_error(str(exc))

    return wrapper
