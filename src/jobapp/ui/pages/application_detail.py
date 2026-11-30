"""Application detail: fields, status + history, posting, letter versions and export."""

from __future__ import annotations

from datetime import date
from typing import Any

from nicegui import run, ui

from jobapp.app_context import AppContext
from jobapp.db.models import Application, LetterVersion
from jobapp.domain.schemas import GapHandling, GenerationOptions, Length, Mode, Tone
from jobapp.domain.status import ALL_STATUS_VALUES, ApplicationStatus, StatusTransitionError
from jobapp.export.exporter import FORMATS, export_letter, remaining_placeholders
from jobapp.generation.fact_pack import build_facts
from jobapp.generation.pipeline import generate_letter
from jobapp.llm.base import LLMError
from jobapp.llm.registry import PROVIDERS, build_provider
from jobapp.services import application_service, letter_service, profile_service, reminders
from jobapp.services.application_service import ApplicationInput
from jobapp.services.letter_service import FinalizeBlockedError, LetterNotReadyError
from jobapp.ui.components.common import (
    COVERAGE_LABELS,
    COVERAGE_TONES,
    STATUS_TONES,
    callout,
    card_header,
    confirm,
    confirm_cloud,
    current_settings,
    date_input,
    empty_state,
    notify_error,
    parse_date,
    pill,
    status_badge,
)
from jobapp.ui.pages.new_application import PostingForm


def page(ctx: AppContext, app_id: int) -> None:
    try:
        with ctx.db.session() as s:
            app = application_service.get_application(s, app_id)
            settings = current_settings(ctx)
            stale = reminders.is_stale(app, settings.reminder_days)
            idle = reminders.days_since_activity(app)
    except LookupError:
        empty_state(
            "Application not found",
            icon="sym_r_search_off",
            hint="It may have been deleted. Go back to the list to pick another one.",
        )
        ui.button(
            "Back to applications",
            icon="sym_r_arrow_back",
            on_click=lambda: ui.navigate.to("/applications"),
        ).props("flat color=primary").classes("self-center")
        return

    with ui.row().classes("w-full items-start gap-3 no-wrap"):
        ui.button(icon="sym_r_arrow_back", on_click=lambda: ui.navigate.to("/applications")).props(
            "flat round color=grey-5"
        ).classes("mt-1").tooltip("Back to applications")
        with ui.column().classes("gap-2"):
            ui.label(app.job_title).classes("page-title").mark("detail-title")
            with ui.row().classes("items-center gap-x-4 gap-y-1 muted text-sm"):
                with ui.row().classes("items-center gap-1 no-wrap"):
                    ui.icon("sym_r_apartment").classes("text-base")
                    ui.label(app.company).classes("font-semibold")
                if app.location:
                    with ui.row().classes("items-center gap-1 no-wrap"):
                        ui.icon("sym_r_location_on").classes("text-base")
                        ui.label(app.location)
                if app.url:
                    with ui.link(target=app.url, new_tab=True).classes(
                        "row items-center gap-1 no-wrap muted"
                    ):
                        ui.icon("sym_r_open_in_new").classes("text-base")
                        ui.label("Posting")
            with ui.row().classes("items-center gap-2"):
                status_badge(app.status).mark("detail-status")
                if stale:
                    pill(f"No update for {idle} days — follow up?", "amber", icon="sym_r_alarm")
                if app.posting and app.posting.no_cover_letter_flag:
                    pill("Posting: no cover letter", "amber", icon="sym_r_block")

    with ui.tabs().classes("w-full underline-tabs").props("align=left") as tabs:
        t_overview = ui.tab("Overview", icon="sym_r_dashboard")
        t_letter = ui.tab("Letter", icon="sym_r_edit_document")
        t_posting = ui.tab("Posting", icon="sym_r_article")
        t_history = ui.tab("History", icon="sym_r_history")
    with ui.tab_panels(tabs, value=t_overview).classes("w-full"):
        with ui.tab_panel(t_overview):
            _overview(ctx, app)
        with ui.tab_panel(t_letter):
            _letters(ctx, app_id)
        with ui.tab_panel(t_posting):
            _posting(ctx, app)
        with ui.tab_panel(t_history):
            _history(app)


# --------------------------------------------------------------------------- overview


def _overview(ctx: AppContext, app: Application) -> None:
    with ui.element("div").classes("split-grid"):
        with ui.card().classes("w-full"):
            card_header("Details", "sym_r_info", "Company, role, dates and contacts")
            with ui.element("div").classes("form-grid"):
                company = ui.input("Company", value=app.company)
                title = ui.input("Job title", value=app.job_title)
                url = ui.input("URL", value=app.url or "")
                location = ui.input("Location", value=app.location or "")
            ui.label("Dates").classes("eyebrow mt-2")
            with ui.element("div").classes("form-grid-3"):
                found = date_input("Date found", app.date_found)
                applied = date_input("Date applied", app.date_applied)
                deadline = date_input("Deadline", app.deadline)
            ui.label("Contact & salary").classes("eyebrow mt-2")
            with ui.element("div").classes("form-grid-3"):
                salary = ui.input("Salary expectation", value=app.salary_expectation or "")
                contact = ui.input("Contact person", value=app.contact_person or "")
                email = ui.input("Contact email", value=app.contact_email or "")
            notes = ui.textarea("Notes", value=app.notes or "").classes("w-full").props("autogrow")

            def save() -> None:
                data = ApplicationInput(
                    company=company.value,
                    job_title=title.value,
                    url=url.value,
                    location=location.value,
                    date_found=parse_date(found.value),
                    date_applied=parse_date(applied.value),
                    deadline=parse_date(deadline.value),
                    salary_expectation=salary.value,
                    contact_person=contact.value,
                    contact_email=email.value,
                    notes=notes.value,
                )
                try:
                    with ctx.db.session() as s:
                        application_service.update_application(s, app.id, data)
                except ValueError as exc:
                    notify_error(str(exc))
                    return
                ui.notify("Saved.", type="positive")

            with ui.row().classes("w-full items-center justify-between mt-2"):
                ui.button(
                    "Delete", icon="sym_r_delete", on_click=lambda: _delete(ctx, app.id)
                ).props("flat color=negative")
                ui.button("Save details", icon="sym_r_check", on_click=save).props("color=primary")

        with ui.card().classes("w-full"):
            card_header(
                "Status",
                "sym_r_swap_horiz",
                "Move the application along",
                tone=STATUS_TONES.get(app.status, "slate"),
            )
            with ui.row().classes("items-center gap-2"):
                ui.label("Current").classes("subtle text-sm")
                status_badge(app.status)
            target = (
                ui.select(list(ALL_STATUS_VALUES), value=app.status, label="New status")
                .classes("w-full")
                .mark("status-select")
            )
            note = ui.input("Note (optional)").classes("w-full")

            async def change() -> None:
                reopen = False
                current = ApplicationStatus(app.status)
                if current.is_closed and target.value != current.value:
                    reopen = await confirm(
                        "Re-open application?",
                        f"This application is **{current.value}**. Change it to "
                        f"**{target.value}**?",
                        ok="Re-open",
                    )
                    if not reopen:
                        return
                try:
                    with ctx.db.session() as s:
                        changed = application_service.change_status(
                            s, app.id, target.value, note=note.value, reopen=reopen
                        )
                except StatusTransitionError as exc:
                    notify_error(str(exc))
                    return
                if changed:
                    ui.notify(f"Status changed to {target.value}.", type="positive")
                    ui.navigate.reload()
                else:
                    ui.notify("Status unchanged.")

            ui.button("Change status", icon="sym_r_arrow_forward", on_click=change).props(
                "color=primary"
            ).classes("w-full").mark("change-status")
            if app.status == ApplicationStatus.APPLIED.value:
                ui.element("div").classes("divider my-1")

                def followed_up() -> None:
                    with ctx.db.session() as s:
                        application_service.mark_followed_up(s, app.id)
                    ui.notify("Follow-up recorded; reminder timer reset.", type="positive")

                ui.label("Sent a reminder email or called them?").classes("subtle text-xs")
                ui.button(
                    "Mark followed up", icon="sym_r_mark_email_read", on_click=followed_up
                ).props("outline").classes("w-full")


async def _delete(ctx: AppContext, app_id: int) -> None:
    if not await confirm(
        "Delete application?",
        "This removes the application, its posting, history and all letter versions.",
        ok="Delete",
        danger=True,
    ):
        return
    with ctx.db.session() as s:
        application_service.delete_application(s, app_id)
    ui.notify("Deleted.", type="positive")
    ui.navigate.to("/applications")


# --------------------------------------------------------------------------- posting


def _posting(ctx: AppContext, app: Application) -> None:
    posting = app.posting
    with ui.card().classes("w-full"):
        card_header(
            "Extracted fields",
            "sym_r_article",
            "Correct anything that was picked up wrongly",
            tone="teal",
        )
        form = PostingForm()
        if posting is not None:
            form.title.value = posting.title or app.job_title
            form.company.value = posting.company or app.company
            form.location.value = posting.location or ""
            form.requirements.value = "\n".join(
                r.text for r in posting.requirements if r.kind == "required"
            )
            form.nice.value = "\n".join(
                r.text for r in posting.requirements if r.kind == "nice_to_have"
            )
            form.tech.value = list(posting.tech_stack or [])
            form.instructions.value = posting.application_instructions or ""
            form.no_letter.value = posting.no_cover_letter_flag
            form.method = posting.extraction_method
            form.model = posting.extraction_model
            form.language = posting.detected_language
            ui.label(
                f"Extraction: {posting.extraction_method}"
                + (f" ({posting.extraction_model})" if posting.extraction_model else "")
                + (f" · language: {posting.detected_language}" if posting.detected_language else "")
            ).classes("subtle text-xs")
        else:
            form.title.value, form.company.value = app.job_title, app.company

        def save() -> None:
            parsed = form.parsed()
            parsed.method = "manual" if posting is None else parsed.method
            with ctx.db.session() as s:
                application_service.update_posting(s, app.id, parsed)
            ui.notify("Posting fields saved. Generate a new letter to use them.", type="positive")

        with ui.row().classes("w-full justify-end"):
            ui.button("Save posting fields", icon="sym_r_check", on_click=save).props(
                "color=primary"
            )
    if posting is not None and posting.raw_text:
        with ui.expansion("Original posting text", icon="sym_r_description").classes("w-full mt-4"):
            ui.label(posting.raw_text).classes("whitespace-pre-wrap text-sm muted p-2")


# --------------------------------------------------------------------------- history


def _history(app: Application) -> None:
    with ui.card().classes("w-full"):
        card_header("Status history", "sym_r_history", "Every change, newest first", tone="violet")
        _timeline(app)


def _timeline(app: Application) -> None:
    with ui.timeline(side="right", color="primary").props("layout=dense").classes("w-full"):
        for h in reversed(app.status_history):
            when = h.changed_at.astimezone().strftime("%d/%m/%Y %H:%M")
            title = (
                f"{h.from_status} → {h.to_status}" if h.from_status else f"Created: {h.to_status}"
            )
            ui.timeline_entry(h.note or "", title=title, subtitle=when)


# --------------------------------------------------------------------------- letters


def _letters(ctx: AppContext, app_id: int) -> None:
    state: dict[str, Any] = {"selected": None}

    with ctx.db.session() as s:
        app = application_service.get_application(s, app_id)
        defaults = letter_service.default_options(s)
        problems = profile_service.readiness_problems(profile_service.get_profile(s))
        no_letter = bool(app.posting and app.posting.no_cover_letter_flag)
        has_posting = bool(app.posting and app.posting.requirements)
    settings = current_settings(ctx)
    info = PROVIDERS[settings.provider]

    if no_letter:
        with callout("No cover letter needed", "warning", "sym_r_block"):
            ui.label(
                "The posting says no cover letter is needed. Consider 'Message only' for a short "
                "application-form text, or skip the letter."
            ).classes("muted text-sm")
    if problems:
        with callout("Your profile is not ready for letters yet", "warning", "sym_r_person_alert"):
            for p in problems:
                ui.label(p).classes("muted text-sm")
            ui.button(
                "Open profile",
                icon="sym_r_arrow_forward",
                on_click=lambda: ui.navigate.to("/profile"),
            ).props("flat dense color=warning").classes("mt-1 -ml-2")
    if not has_posting:
        with callout(None, "info"):
            ui.label(
                "No requirements saved for this application. Add them in the Posting tab for a "
                "better match and a gap report."
            ).classes("muted text-sm")

    with ui.card().classes("w-full mb-4"):
        card_header("Generate", "sym_r_auto_awesome", "Choose the style, then generate a draft")
        with (
            ui.element("div")
            .classes("w-full")
            .style("display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(150px,1fr))")
        ):
            mode = ui.select(
                {Mode.LETTER.value: "Cover letter", Mode.MESSAGE.value: "Message only"},
                value=Mode.MESSAGE.value if no_letter else Mode.LETTER.value,
                label="Mode",
            )
            length = ui.select(
                {Length.SHORT.value: "Short", Length.STANDARD.value: "Standard"},
                value=defaults.length.value,
                label="Length",
            )
            tone = ui.select([t.value for t in Tone], value=defaults.tone.value, label="Tone")
            gaps = ui.select(
                {
                    GapHandling.HONEST_SENTENCE.value: "Honest sentence",
                    GapHandling.PLACEHOLDER.value: "Placeholder",
                    GapHandling.OMIT.value: "Leave out",
                },
                value=defaults.gap_handling.value,
                label="Gaps",
            )
            ui.select({"en": "English"}, value="en", label="Language")
        with ui.row().classes("w-full items-center gap-3"):
            gen_btn = (
                ui.button(f"Generate with {info.label}", icon="sym_r_auto_awesome")
                .props("color=primary")
                .mark("generate")
            )
            tpl_btn = (
                ui.button("Template (no AI)", icon="sym_r_description")
                .props("outline")
                .mark("generate-template")
            )
            if not info.is_local:
                pill(
                    "Sends the posting and selected facts to the provider",
                    "amber",
                    icon="sym_r_cloud",
                )
            if settings.provider == "template":
                gen_btn.set_visibility(False)

    def options() -> GenerationOptions:
        return GenerationOptions(
            mode=Mode(mode.value),
            length=Length(length.value),
            tone=Tone(tone.value),
            gap_handling=GapHandling(gaps.value),
        )

    async def generate(use_template: bool) -> None:
        try:
            with ctx.db.session() as s:
                doc, job = letter_service.prepare_generation(s, app_id)
        except LetterNotReadyError as exc:
            notify_error("Profile not ready: " + " ".join(exc.problems))
            return
        current = current_settings(ctx)
        provider = None if use_template else build_provider(current.provider, ctx.settings, current)
        if provider is not None and not await confirm_cloud(ctx, "generate a letter"):
            return
        opts = options()
        button = tpl_btn if use_template else gen_btn
        button.props("loading")
        try:
            result = await run.io_bound(generate_letter, doc, job, opts, provider)
        except LLMError as exc:
            notify_error(f"{exc} — you can use the template mode instead.")
            return
        finally:
            button.props(remove="loading")
        with ctx.db.session() as s:
            version = letter_service.save_generation(s, app_id, result, opts)
            state["selected"] = version.id
        for note in result.notes:
            ui.notify(note, type="warning", multi_line=True)
        ui.notify(f"Saved as version {version.version_no}.", type="positive")
        versions.refresh()

    gen_btn.on_click(lambda: generate(False))
    tpl_btn.on_click(lambda: generate(True))

    @ui.refreshable
    def versions() -> None:
        with ctx.db.session() as s:
            app = application_service.get_application(s, app_id)
            letters = list(app.letters)
            profile = profile_service.get_profile(s)
            fact_text = (
                {f.id: f.text for f in build_facts(profile_service.profile_to_doc(profile)).facts}
                if profile
                else {}
            )
            company, title = app.company, app.job_title
        if not letters:
            with ui.column().classes("w-full items-center py-10 gap-2"):
                ui.icon("sym_r_edit_document").classes("subtle").style("font-size:36px")
                ui.label("No letter yet. Generate one above.").classes("muted")
            return
        if state["selected"] not in {v.id for v in letters}:
            state["selected"] = letters[-1].id
        options_map = {
            v.id: f"v{v.version_no} · {v.origin} · {v.created_at.astimezone():%d/%m/%Y %H:%M}"
            + (" · FINAL" if v.is_final else "")
            for v in reversed(letters)
        }
        ui.select(
            options_map,
            value=state["selected"],
            label="Version",
            on_change=lambda e: (state.update(selected=e.value), versions.refresh()),
        ).classes("w-96 max-w-full mb-2").mark("version-select")
        version = next(v for v in letters if v.id == state["selected"])
        _version_view(ctx, app_id, version, fact_text, company, title, versions.refresh, state)

    versions()


def _version_view(
    ctx: AppContext,
    app_id: int,
    v: LetterVersion,
    fact_text: dict[str, str],
    company: str,
    title: str,
    refresh: Any,
    state: dict[str, Any],
) -> None:
    with ui.element("div").classes("letter-grid"):
        with ui.card().classes("w-full"):
            meta = f"{v.origin} · {v.mode}"
            if v.provider:
                meta += f" · {v.provider}" + (f" ({v.model})" if v.model else "")
            with ui.row().classes("w-full items-center justify-between gap-2"):
                with ui.row().classes("items-center gap-2"):
                    ui.label(f"Version {v.version_no}").classes("card-title")
                    if v.is_final:
                        pill("Final", "mint", icon="sym_r_verified")
                with ui.row().classes("items-center gap-2"):
                    ui.label(meta).classes("subtle text-xs")
                    if v.is_cloud:
                        pill("cloud", "amber", icon="sym_r_cloud")
                    else:
                        pill("local", "mint", icon="sym_r_lock")
            editor = (
                ui.textarea(value=v.body_text)
                .classes("w-full")
                .props("autogrow input-style='line-height:1.65'")
                .mark("letter-editor")
            )

            async def save_edit() -> None:
                with ctx.db.session() as s:
                    new = letter_service.save_edited_version(s, app_id, editor.value, v.id)
                    state["selected"] = new.id
                    status = new.validation_status
                ui.notify(
                    f"Saved as a new version (check: {status}).",
                    type="positive" if status == "passed" else "warning",
                )
                refresh()

            async def finalize() -> None:
                try:
                    with ctx.db.session() as s:
                        letter_service.mark_final(s, v.id)
                except FinalizeBlockedError as exc:
                    if not await confirm(
                        "Unsupported sentences",
                        f"{exc}\n\nI have checked the highlighted sentences and they are true.",
                        ok="Confirm and mark final",
                    ):
                        return
                    with ctx.db.session() as s:
                        letter_service.mark_final(s, v.id, acknowledge=True)
                ui.notify("Marked as final.", type="positive")
                refresh()

            async def export(fmt: str) -> None:
                text = editor.value
                if text != v.body_text:
                    notify_error("You have unsaved edits. Save them as a new version first.")
                    return
                placeholders = remaining_placeholders(text)
                if placeholders and not await confirm(
                    "Placeholders left",
                    "The letter still contains [[...]] placeholders:\n\n"
                    + "\n".join(f"- {p}" for p in placeholders)
                    + "\n\nExport anyway?",
                    ok="Export anyway",
                ):
                    return
                path = export_letter(
                    text,
                    fmt,  # type: ignore[arg-type]
                    ctx.paths.exports,
                    company=company,
                    title=title,
                    version_no=v.version_no,
                    day=date.today(),
                )
                ui.download.file(path)
                ui.notify(f"Saved {path}", type="positive")

            with ui.row().classes("w-full items-center justify-between gap-2"):
                with ui.row().classes("gap-2"):
                    ui.button("Save as new version", icon="sym_r_save", on_click=save_edit).props(
                        "color=primary"
                    ).mark("save-version")
                    ui.button("Mark final", icon="sym_r_verified", on_click=finalize).props(
                        "outline"
                    )
                with ui.row().classes("items-center gap-1"):
                    ui.label("Export").classes("subtle text-xs mr-1")
                    for fmt in FORMATS:
                        ui.button(
                            fmt.upper(),
                            icon="sym_r_download",
                            on_click=lambda _, f=fmt: export(f),
                        ).props("flat dense size=sm color=grey-4")

        with ui.column().classes("w-full gap-5"):
            _validation_view(v)
            _gap_view(v, fact_text)


def _validation_view(v: LetterVersion) -> None:
    tones = {"passed": "mint", "warnings": "amber", "failed": "rose"}
    icons = {"passed": "sym_r_verified_user", "warnings": "sym_r_shield", "failed": "sym_r_gpp_bad"}
    labels = {
        "passed": "Fact check passed",
        "warnings": "Fact check: warnings",
        "failed": "Fact check: possible invented facts",
    }
    tone = tones[v.validation_status]
    with ui.card().classes("w-full").mark("validation"):
        card_header("Fact check", icons[v.validation_status], tone=tone)
        with ui.row().classes("items-center gap-2"):
            pill(labels[v.validation_status], tone)
            if v.warnings_acknowledged:
                pill("reviewed by you", "slate")
        for issue in v.validation_issues:
            issue_tone = "rose" if issue.get("severity") == "error" else "amber"
            with ui.row().classes("w-full items-start gap-2 no-wrap"):
                ui.element("span").classes(f"dot bg-tone-{issue_tone}").style("margin-top:7px")
                with ui.column().classes("gap-1"):
                    ui.label(str(issue.get("message"))).classes("text-sm")
                    if issue.get("sentence"):
                        ui.label(f"“{issue['sentence']}”").classes("subtle text-xs italic")
        placeholders = remaining_placeholders(v.body_text)
        if placeholders:
            pill(f"{len(placeholders)} placeholder(s) to fill in before sending", "amber")
        ui.label(
            "The check is automatic and not perfect: read every sentence before sending."
        ).classes("subtle text-xs")


def _gap_view(v: LetterVersion, fact_text: dict[str, str]) -> None:
    with ui.card().classes("w-full").mark("gap-report"):
        card_header(
            "Gap report", "sym_r_checklist", "How your profile covers each requirement", tone="teal"
        )
        if not v.gap_items:
            ui.label("No requirements were available.").classes("muted text-sm")
        counts: dict[str, int] = {}
        for g in v.gap_items:
            counts[g.coverage] = counts.get(g.coverage, 0) + 1
        if counts:
            with ui.row().classes("gap-2"):
                for k, n in counts.items():
                    pill(f"{COVERAGE_LABELS[k]}: {n}", COVERAGE_TONES[k])
        for g in v.gap_items:
            with ui.column().classes("list-row w-full gap-1"):
                with ui.row().classes("w-full items-start justify-between no-wrap gap-2"):
                    kind = "" if g.kind == "required" else " (nice to have)"
                    ui.label(g.requirement_text + kind).classes("text-sm")
                    pill(COVERAGE_LABELS[g.coverage], COVERAGE_TONES[g.coverage]).classes(
                        "shrink-0"
                    )
                if g.evidence_fact_ids:
                    with ui.row().classes("gap-1"):
                        for fid in g.evidence_fact_ids:
                            with ui.chip(fid, icon="sym_r_link").props("dense outline"):
                                ui.tooltip(fact_text.get(fid, "(fact changed since)"))
                if g.note:
                    ui.label(g.note).classes("subtle text-xs")
