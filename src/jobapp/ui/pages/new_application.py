"""New application: paste a posting, extract fields, correct them, save."""

from __future__ import annotations

from typing import Any

from nicegui import run, ui

from jobapp.app_context import AppContext
from jobapp.domain.schemas import ParsedPosting
from jobapp.llm.registry import build_provider
from jobapp.posting.parser import ParseResult, parse_posting
from jobapp.services import application_service
from jobapp.services.application_service import ApplicationInput
from jobapp.ui.components.common import (
    blank_to_none,
    callout,
    confirm,
    confirm_cloud,
    current_settings,
    date_input,
    notify_error,
    page_header,
    parse_date,
    pill,
)


def lines(text: str | None) -> list[str]:
    return [line.strip(" -•*\t") for line in (text or "").splitlines() if line.strip(" -•*\t")]


class PostingForm:
    """Editable extracted fields (shared with the detail page)."""

    def __init__(self) -> None:
        with ui.element("div").classes("form-grid"):
            self.title = ui.input("Job title *").mark("title")
            self.company = ui.input("Company *").mark("company")
            self.location = ui.input("Location").classes("col-span-full")
        ui.label("Requirements").classes("eyebrow mt-2")
        self.requirements = (
            ui.textarea("Must have (one per line)").classes("w-full").props("autogrow")
        )
        self.nice = ui.textarea("Nice to have (one per line)").classes("w-full").props("autogrow")
        self.tech = ui.input_chips("Tech stack", new_value_mode="add-unique").classes("w-full")
        ui.label("How to apply").classes("eyebrow mt-2")
        self.instructions = (
            ui.textarea("Application instructions").classes("w-full").props("autogrow")
        )
        self.no_letter = ui.checkbox("The posting says: no cover letter / CV only")
        self.method = "manual"
        self.model: str | None = None
        self.language: str | None = None

    def fill(self, p: ParsedPosting) -> None:
        self.title.value = p.title or self.title.value
        self.company.value = p.company or self.company.value
        self.location.value = p.location or self.location.value
        self.requirements.value = "\n".join(p.requirements)
        self.nice.value = "\n".join(p.nice_to_haves)
        self.tech.value = list(p.tech_stack)
        self.instructions.value = p.application_instructions or ""
        self.no_letter.value = p.no_cover_letter
        self.method, self.model, self.language = p.method, p.model, p.language

    def parsed(self) -> ParsedPosting:
        return ParsedPosting(
            title=blank_to_none(self.title.value),
            company=blank_to_none(self.company.value),
            location=blank_to_none(self.location.value),
            requirements=lines(self.requirements.value),
            nice_to_haves=lines(self.nice.value),
            tech_stack=list(self.tech.value or []),
            application_instructions=blank_to_none(self.instructions.value),
            no_cover_letter=bool(self.no_letter.value),
            language=self.language,
            method=self.method,
            model=self.model,
        )


def _step(number: int, title: str, subtitle: str) -> None:
    with ui.row().classes("items-center gap-3 no-wrap"):
        ui.label(str(number)).classes("step-badge")
        with ui.column().classes("gap-0"):
            ui.label(title).classes("card-title")
            ui.label(subtitle).classes("card-subtitle")


def page(ctx: AppContext) -> None:
    state: dict[str, Any] = {"result": None}
    page_header(
        "New application",
        "Paste a job posting, let jobapp pull out the details, then review and save.",
    )

    with ui.element("div").classes("even-grid"):
        with ui.card().classes("w-full"):
            _step(1, "Paste the posting", "The full text works best — copy it straight from the ad")
            raw = (
                ui.textarea(placeholder="Paste the job posting text here…")
                .classes("w-full")
                .props("rows=16")
                .mark("posting-text")
            )
            with ui.row().classes("w-full items-center justify-between gap-2"):
                extract_btn = (
                    ui.button("Extract fields", icon="sym_r_auto_awesome")
                    .props("color=primary")
                    .mark("extract")
                )
                settings = current_settings(ctx)
                mode = "offline parser" if settings.provider == "template" else settings.provider
                pill(f"using {mode}", "slate", icon="sym_r_memory")
            warnings_box = ui.column().classes("w-full gap-2")
        with ui.card().classes("w-full"):
            _step(2, "Review and save", "Check every field — you can edit anything later")
            form = PostingForm()
            ui.label("Tracking").classes("eyebrow mt-2")
            url = ui.input("Posting URL").classes("w-full")
            with ui.element("div").classes("form-grid"):
                deadline = date_input("Deadline")
                salary = ui.input("Salary expectation")
                contact = ui.input("Contact person")
                contact_email = ui.input("Contact email")
            notes = ui.textarea("Notes").classes("w-full").props("autogrow")
            with ui.row().classes("w-full justify-end"):
                save_btn = (
                    ui.button("Save application", icon="sym_r_check")
                    .props("color=primary")
                    .mark("save")
                )

    async def extract() -> None:
        text = raw.value or ""
        if not text.strip():
            notify_error("Paste the job posting first.")
            return
        settings = current_settings(ctx)
        provider = build_provider(settings.provider, ctx.settings, settings)
        if provider is not None and not await confirm_cloud(ctx, "extract posting fields"):
            provider = None
        extract_btn.props("loading")
        try:
            result: ParseResult = await run.io_bound(parse_posting, text, provider)
        finally:
            extract_btn.props(remove="loading")
        state["result"] = result
        form.fill(result.parsed)
        warnings_box.clear()
        with warnings_box:
            if result.parsed.no_cover_letter:
                with callout(
                    "This posting asks for no cover letter (CV only).", "warning", "sym_r_block"
                ).mark("no-letter-banner"):
                    ui.label("You can still write a short 'message only' text later.").classes(
                        "muted text-sm"
                    )
            for w in result.parsed.warnings:
                with ui.row().classes("items-center gap-2 no-wrap"):
                    ui.icon("sym_r_warning").classes("text-tone-amber")
                    ui.label(w).classes("muted text-sm")
            how = "AI" if result.parsed.method == "llm" else "offline parser"
            with ui.row().classes("items-center gap-2 no-wrap"):
                ui.icon("sym_r_check_circle").classes("text-tone-mint")
                ui.label(f"Extracted with the {how}. Check every field on the right.").classes(
                    "muted text-sm"
                )

    async def save() -> None:
        parsed = form.parsed()
        if not parsed.title or not parsed.company:
            notify_error("Job title and company are required.")
            return
        data = ApplicationInput(
            company=parsed.company,
            job_title=parsed.title,
            url=url.value,
            location=parsed.location,
            deadline=parse_date(deadline.value),
            salary_expectation=salary.value,
            contact_person=contact.value,
            contact_email=contact_email.value,
            notes=notes.value,
        )
        with ctx.db.session() as s:
            dupes = application_service.find_duplicates(
                s, url=url.value, company=parsed.company, job_title=parsed.title
            )
            dupe_text = ", ".join(
                f"#{d.id} {d.company} — {d.job_title} ({d.status})" for d in dupes
            )
        if dupes and not await confirm(
            "Possible duplicate", f"Similar application(s) exist: {dupe_text}. Save anyway?"
        ):
            return
        result: ParseResult | None = state["result"]
        text = raw.value or ""
        with ctx.db.session() as s:
            app = application_service.create_application(
                s,
                data,
                posting=parsed if (text.strip() or parsed.requirements) else None,
                raw_posting=text or None,
                normalized_posting=result.normalized.text if result else None,
            )
            app_id = app.id
        ui.notify("Application saved.", type="positive")
        ui.navigate.to(f"/applications/{app_id}")

    extract_btn.on_click(extract)
    save_btn.on_click(save)
