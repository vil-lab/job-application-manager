"""Settings: model provider (privacy choice), models, reminders, data location."""

from __future__ import annotations

from collections.abc import Callable

from nicegui import run, ui

from jobapp.app_context import AppContext
from jobapp.llm.registry import PROVIDERS, model_for, provider_status
from jobapp.services.settings_service import (
    PROVIDER_CHOICES,
    give_cloud_consent,
    load_settings,
    save_settings,
)
from jobapp.ui.components.common import (
    CLOUD_WARNING,
    card_header,
    confirm,
    notify_error,
    page_header,
    pill,
)

PROVIDER_ICONS = {
    "template": "sym_r_description",
    "ollama": "sym_r_computer",
    "anthropic": "sym_r_cloud",
    "gemini": "sym_r_cloud",
}


def page(ctx: AppContext, refresh_badge: Callable[[], None]) -> None:
    with ctx.db.session() as s:
        current = load_settings(s)

    actions = page_header("Settings", "Choose where AI runs, tune reminders and manage your data.")

    provider: dict[str, str] = {"value": current.provider}

    def choose(key: str) -> None:
        provider["value"] = key
        tiles.refresh()

    with ui.card().classes("w-full"):
        card_header(
            "Language model provider",
            "sym_r_neurology",
            "Local options keep everything on this computer. Cloud options send the job posting "
            "and the selected profile facts (never your contact details) to the provider.",
        )

        @ui.refreshable
        def tiles() -> None:
            with ui.column().classes("w-full gap-2").mark("provider-radio"):
                for key in PROVIDER_CHOICES:
                    info = PROVIDERS[key]
                    active = key == provider["value"]
                    tile = ui.element("div").classes("choice-tile" + (" active" if active else ""))
                    tile.props(f'tabindex=0 role=radio aria-checked="{str(active).lower()}"')
                    tile.on("click", lambda _, k=key: choose(k))
                    tile.on("keydown.enter", lambda _, k=key: choose(k))
                    with tile:
                        tone = "mint" if info.is_local else "amber"
                        with ui.element("div").classes(f"icon-tile tone-{tone}"):
                            ui.icon(PROVIDER_ICONS.get(key, "sym_r_neurology"))
                        with ui.column().classes("gap-0 grow"):
                            with ui.row().classes("items-center gap-2"):
                                ui.label(info.label).classes("font-semibold")
                                pill("Local" if info.is_local else "Cloud", tone)
                            ui.label(info.description).classes("muted text-sm")
                        ui.icon(
                            "sym_r_radio_button_checked"
                            if active
                            else "sym_r_radio_button_unchecked"
                        ).classes("text-xl " + ("text-primary" if active else "subtle"))

        tiles()

        with (
            ui.expansion("Models", icon="sym_r_tune").classes("w-full"),
            ui.column().classes("w-full p-3 gap-3"),
        ):
            with ui.element("div").classes("form-grid-3"):
                anthropic_model = ui.input(
                    "Anthropic model", value=model_for("anthropic", ctx.settings, current) or ""
                )
                gemini_model = ui.input(
                    "Gemini model", value=model_for("gemini", ctx.settings, current) or ""
                )
                ollama_model = ui.input(
                    "Ollama model", value=model_for("ollama", ctx.settings, current) or ""
                )
            with ui.row().classes("items-center gap-2 no-wrap"):
                ui.icon("sym_r_key").classes("subtle")
                ui.label(
                    "API keys are read from environment variables / .env only "
                    "(ANTHROPIC_API_KEY, GEMINI_API_KEY). "
                    "They are never stored in the database."
                ).classes("subtle text-xs")

        with ui.row().classes("w-full items-center gap-3"):
            check_btn = ui.button("Check availability", icon="sym_r_network_check").props("outline")
            status = ui.label().classes("pill no-dot")
            status.set_visibility(False)

        async def test() -> None:
            with ctx.db.session() as s:
                settings = load_settings(s)
            settings.provider = provider["value"]
            settings.anthropic_model = anthropic_model.value or None
            settings.gemini_model = gemini_model.value or None
            settings.ollama_model = ollama_model.value or None
            check_btn.props("loading")
            try:
                ok, message = await run.io_bound(
                    provider_status, provider["value"], ctx.settings, settings
                )
            finally:
                check_btn.props(remove="loading")
            status.text = message
            status.classes(replace="pill no-dot " + ("tone-mint" if ok else "tone-rose"))
            status.set_visibility(True)

        check_btn.on_click(test)

    with ui.card().classes("w-full"):
        card_header(
            "Follow-up reminders",
            "sym_r_notifications",
            "Applications in 'Applied' without an update get flagged on the dashboard",
            tone="amber",
        )
        reminder = (
            ui.number(
                "Remind me after (days)",
                value=current.reminder_days,
                min=1,
                max=365,
                precision=0,
            )
            .classes("w-64")
            .mark("reminder-days")
        )

    async def save() -> None:
        with ctx.db.session() as s:
            settings = load_settings(s)
        new_provider = provider["value"]
        if PROVIDERS[new_provider].is_local is False and not settings.has_cloud_consent:
            accepted = await confirm(
                "Use a cloud provider?",
                CLOUD_WARNING.format(label=PROVIDERS[new_provider].label)
                + "\n\nYou will be asked again before each request.",
                ok="I understand",
            )
            if not accepted:
                choose(settings.provider)
                return
            with ctx.db.session() as s:
                settings = give_cloud_consent(s)
        settings.provider = new_provider
        settings.anthropic_model = anthropic_model.value or None
        settings.gemini_model = gemini_model.value or None
        settings.ollama_model = ollama_model.value or None
        try:
            settings.reminder_days = int(reminder.value or 14)
            with ctx.db.session() as s:
                save_settings(s, settings)
        except ValueError as exc:
            notify_error(str(exc))
            return
        refresh_badge()
        ui.notify("Settings saved.", type="positive")

    with actions:
        ui.button("Save settings", icon="sym_r_check", on_click=save).props("color=primary").mark(
            "save-settings"
        )

    with ui.card().classes("w-full"):
        card_header(
            "Your data",
            "sym_r_folder_open",
            "Everything stays in this folder. Nothing is synced or uploaded unless you choose a "
            "cloud model provider above.",
            tone="teal",
        )
        with ui.column().classes("w-full gap-2"):
            for label, path in (
                ("Data folder", ctx.paths.root),
                ("Database", ctx.paths.db_file),
                ("Exports", ctx.paths.exports),
            ):
                with ui.row().classes("list-row w-full items-center justify-between gap-3"):
                    ui.label(label).classes("muted text-sm")
                    ui.label(str(path)).classes("mono muted break-all")

        def backup() -> None:
            path = ctx.db.backup(ctx.paths.backups)
            if path:
                ui.notify(f"Backup written to {path}", type="positive")
            else:
                ui.notify("Nothing to back up yet.")

        ui.button("Back up database now", icon="sym_r_backup", on_click=backup).props("outline")
