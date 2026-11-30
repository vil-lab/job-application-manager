"""Profile editor: the single source of truth for letters."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from nicegui import ui
from pydantic import ValidationError

from jobapp.app_context import AppContext
from jobapp.db.models import Achievement, Profile
from jobapp.domain.schemas import (
    AchievementDoc,
    ContactDoc,
    EducationDoc,
    ExperienceDoc,
    GapHandling,
    LanguageDoc,
    Length,
    PreferencesDoc,
    ProjectDoc,
    ReferenceDoc,
    SkillDoc,
    Tone,
)
from jobapp.domain.timeutil import DATE_FORMAT, format_partial_date
from jobapp.paths import examples_dir
from jobapp.services import profile_service
from jobapp.services.profile_service import ProfileImportError
from jobapp.ui.components.common import (
    blank_to_none,
    card_header,
    confirm,
    icon_button,
    notify_error,
    page_header,
    pill,
)

Field = tuple[str, str, str, Any]  # name, label, kind, value


async def form_dialog(
    title: str, fields: list[Field], extra: dict[str, Any] | None = None
) -> dict[str, Any] | None:
    widgets: dict[str, Any] = {}
    with ui.dialog() as dialog, ui.card().classes("w-[40rem] max-w-full"):
        ui.label(title).classes("card-title text-lg")
        for name, label, kind, value in fields:
            if kind == "textarea":
                widgets[name] = (
                    ui.textarea(label, value=value or "").classes("w-full").props("autogrow")
                )
            elif kind == "chips":
                widgets[name] = ui.input_chips(
                    label, value=list(value or []), new_value_mode="add-unique"
                ).classes("w-full")
            elif kind == "number":
                widgets[name] = ui.number(label, value=value, min=0).classes("w-full")
            elif kind == "checkbox":
                widgets[name] = ui.checkbox(label, value=bool(value))
            elif kind.startswith("select:"):
                options = (extra or {})[kind.split(":", 1)[1]]
                widgets[name] = ui.select(options, label=label, value=value).classes("w-full")
            else:
                placeholder = DATE_FORMAT if kind == "month" else ""
                widgets[name] = ui.input(
                    label,
                    value=(format_partial_date(value) if kind == "month" else value) or "",
                    placeholder=placeholder,
                ).classes("w-full")
                if kind == "month":
                    widgets[name].props('hint="Day optional: MM/YYYY or YYYY also work"')
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=lambda: dialog.submit(None)).props("flat color=grey-5")
            ui.button(
                "Save",
                icon="sym_r_check",
                on_click=lambda: dialog.submit({k: w.value for k, w in widgets.items()}),
            ).props("color=primary").mark("dialog-save")
    result = await dialog
    dialog.clear()
    if result is None:
        return None
    return {k: (blank_to_none(v) if isinstance(v, str) else v) for k, v in result.items()}


def _run(action: Callable[[], Any], refresh: Callable[[], Any], ok: str = "Saved.") -> None:
    try:
        action()
    except (ValidationError, ValueError) as exc:
        notify_error(_error_text(exc))
        return
    ui.notify(ok, type="positive")
    refresh()


def _error_text(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
    return str(exc)


def page(ctx: AppContext) -> None:
    page_header(
        "Profile",
        "Enter your experience once. Letters may only use facts written here — nothing else.",
    )
    with ui.element("div").classes("side-grid"):
        with ui.tabs().props("vertical").classes("vertical-tabs w-full") as tabs:
            t_contact = ui.tab("Contact & summary", icon="sym_r_badge")
            t_exp = ui.tab("Experience", icon="sym_r_work_history")
            t_proj = ui.tab("Projects & other", icon="sym_r_rocket_launch")
            t_skills = ui.tab("Skills", icon="sym_r_bolt")
            t_edu = ui.tab("Education & languages", icon="sym_r_school")
            t_refs = ui.tab("References", icon="sym_r_contacts")
            t_prefs = ui.tab("Letter preferences", icon="sym_r_tune")
            t_yaml = ui.tab("Import / export (YAML)", icon="sym_r_data_object")
        content = ui.column().classes("w-full")

    @ui.refreshable
    def body() -> None:
        with ctx.db.session() as s:
            profile = profile_service.get_profile(s)
        with ui.tab_panels(tabs, value=state["tab"]).classes("w-full") as panels:
            panels.on_value_change(lambda e: state.update(tab=e.value))
            with ui.tab_panel(t_contact):
                _contact(ctx, profile, body.refresh)
            with ui.tab_panel(t_exp):
                _experience(ctx, profile, body.refresh)
            with ui.tab_panel(t_proj):
                _projects(ctx, profile, body.refresh)
            with ui.tab_panel(t_skills):
                _skills(ctx, profile, body.refresh)
            with ui.tab_panel(t_edu):
                _education(ctx, profile, body.refresh)
            with ui.tab_panel(t_refs):
                _references(ctx, profile, body.refresh)
            with ui.tab_panel(t_prefs):
                _preferences(ctx, profile, body.refresh)
            with ui.tab_panel(t_yaml):
                _yaml(ctx, profile, body.refresh)

    state: dict[str, Any] = {"tab": t_contact}
    with content:
        body()


def _section_header(title: str, icon: str, subtitle: str, tone: str = "primary") -> ui.row:
    with ui.card().classes("w-full"):
        actions = card_header(title, icon, subtitle, tone=tone)
    return actions


def _item_title(title: str, meta: str | None = None) -> None:
    with ui.column().classes("gap-0"):
        ui.label(title).classes("card-title")
        if meta:
            ui.label(meta).classes("subtle text-xs")


# --------------------------------------------------------------------------- contact


def _contact(ctx: AppContext, profile: Profile | None, refresh: Callable[[], Any]) -> None:
    p = profile
    card = ui.card().classes("w-full")
    with card:
        card_header(
            "Contact & summary",
            "sym_r_badge",
            "Only added to the letter header on your machine — never sent to a language model.",
        )
        fields_box = ui.element("div").classes("form-grid")
    with fields_box:
        fields = {
            "full_name": ui.input("Full name *", value=p.full_name if p else "").mark("full-name"),
            "headline": ui.input("Headline", value=(p.headline if p else "") or ""),
            "email": ui.input("Email", value=(p.email if p else "") or ""),
            "phone": ui.input("Phone", value=(p.phone if p else "") or ""),
            "location": ui.input("Location", value=(p.location if p else "") or ""),
            "website": ui.input("Website", value=(p.website if p else "") or ""),
            "linkedin": ui.input("LinkedIn", value=(p.linkedin if p else "") or ""),
            "github": ui.input("GitHub", value=(p.github if p else "") or ""),
        }
    with card:
        summary = (
            ui.textarea("Summary", value=(p.summary if p else "") or "")
            .classes("w-full")
            .props("autogrow")
        )

    def save() -> None:
        values = {k: blank_to_none(w.value) for k, w in fields.items()}
        contact = ContactDoc(**values)

        def action() -> None:
            with ctx.db.session() as s:
                profile_service.save_contact(s, contact, blank_to_none(summary.value))

        _run(action, refresh)

    def save_checked() -> None:
        try:
            save()
        except ValidationError as exc:
            notify_error(_error_text(exc))

    with card, ui.row().classes("w-full justify-end"):
        ui.button("Save contact & summary", icon="sym_r_check", on_click=save_checked).props(
            "color=primary"
        ).mark("save-contact")


# --------------------------------------------------------------------------- achievements


def _achievement_row(ctx: AppContext, a: Achievement, refresh: Callable[[], Any]) -> None:
    with ui.row().classes("list-row w-full items-start no-wrap gap-3"):
        ui.icon(
            "sym_r_check_circle" if a.is_active else "sym_r_do_not_disturb_on",
        ).classes("text-lg mt-[1px] " + ("text-tone-mint" if a.is_active else "subtle"))
        with ui.column().classes("gap-1 grow"):
            ui.label(a.text).classes("text-sm" + ("" if a.is_active else " subtle"))
            if a.metric_value or a.tag_names:
                with ui.row().classes("gap-1"):
                    if a.metric_value:
                        pill(a.metric_value, "mint", icon="sym_r_trending_up")
                    for t in a.tag_names:
                        pill(t, "slate", dot=False)
        with ui.row().classes("gap-0 no-wrap"):
            icon_button("sym_r_edit", lambda: _edit_achievement(ctx, refresh, a), "Edit")
            icon_button(
                "sym_r_delete",
                lambda: _delete(ctx, "achievement", a.id, refresh),
                "Delete",
                danger=True,
            )


def _achievement_fields(a: Achievement | None) -> list[Field]:
    return [
        ("text", "What you did and the result (one fact)", "textarea", a.text if a else ""),
        ("metric", "Metric, exactly as stated (e.g. 40%)", "text", a.metric_value if a else ""),
        ("tags", "Tags (press Enter after each)", "chips", a.tag_names if a else []),
        ("active", "Use in letters", "checkbox", a.is_active if a else True),
    ]


async def _edit_achievement(
    ctx: AppContext,
    refresh: Callable[[], Any],
    a: Achievement | None = None,
    *,
    experience_id: int | None = None,
    project_id: int | None = None,
) -> None:
    data = await form_dialog("Achievement", _achievement_fields(a))
    if data is None:
        return
    exp_id = a.experience_id if a else experience_id
    proj_id = a.project_id if a else project_id

    def action() -> None:
        doc = AchievementDoc(
            text=data["text"] or "",
            metric=data["metric"],
            tags=data["tags"] or [],
            active=bool(data["active"]),
        )
        with ctx.db.session() as s:
            profile_service.save_achievement(
                s, doc, a.id if a else None, experience_id=exp_id, project_id=proj_id
            )

    _run(action, refresh)


async def _delete(ctx: AppContext, kind: str, item_id: int, refresh: Callable[[], Any]) -> None:
    extra = " and its achievements" if kind in {"experience", "project"} else ""
    if not await confirm(
        f"Delete {kind}?", f"This deletes the {kind}{extra}.", ok="Delete", danger=True
    ):
        return

    def action() -> None:
        with ctx.db.session() as s:
            profile_service.delete_item(s, kind, item_id)

    _run(action, refresh, "Deleted.")


# --------------------------------------------------------------------------- experience


def _experience(ctx: AppContext, profile: Profile | None, refresh: Callable[[], Any]) -> None:
    async def edit(exp: Any = None) -> None:
        data = await form_dialog(
            "Job",
            [
                ("company", "Company *", "text", exp.company if exp else ""),
                ("role", "Role *", "text", exp.role if exp else ""),
                ("location", "Location", "text", exp.location if exp else ""),
                ("start", "Start (DD/MM/YYYY) *", "month", exp.start_month if exp else ""),
                ("end", "End (DD/MM/YYYY, empty = current)", "month", exp.end_month if exp else ""),
                ("employment_type", "Employment type", "text", exp.employment_type if exp else ""),
                ("description", "Description", "textarea", exp.description if exp else ""),
            ],
        )
        if data is None:
            return

        def action() -> None:
            doc = ExperienceDoc(**data)
            with ctx.db.session() as s:
                profile_service.save_experience(s, doc, exp.id if exp else None)

        _run(action, refresh)

    with _section_header(
        "Work history", "sym_r_work_history", "Jobs and the concrete results you achieved there"
    ):
        ui.button("Add job", icon="sym_r_add", on_click=lambda: edit()).props("color=primary").mark(
            "add-job"
        )
    if profile is None or not profile.experiences:
        ui.label("No jobs yet.").classes("muted")
        return
    for exp in profile.experiences:
        with ui.card().classes("w-full"):
            with ui.row().classes("w-full items-start justify-between no-wrap"):
                _item_title(
                    f"{exp.role} — {exp.company}",
                    f"{format_partial_date(exp.start_month)} – "
                    f"{format_partial_date(exp.end_month) or 'present'}"
                    + (f" · {exp.location}" if exp.location else ""),
                )
                with ui.row().classes("gap-0 no-wrap"):
                    icon_button("sym_r_edit", lambda e=exp: edit(e), "Edit job")
                    icon_button(
                        "sym_r_delete",
                        lambda e=exp: _delete(ctx, "experience", e.id, refresh),
                        "Delete job",
                        danger=True,
                    )
            if exp.description:
                ui.label(exp.description).classes("muted text-sm")
            for a in exp.achievements:
                _achievement_row(ctx, a, refresh)
            ui.button(
                "Add achievement",
                icon="sym_r_add",
                on_click=lambda e=exp: _edit_achievement(ctx, refresh, experience_id=e.id),
            ).props("flat dense color=primary")


# --------------------------------------------------------------------------- projects


def _projects(ctx: AppContext, profile: Profile | None, refresh: Callable[[], Any]) -> None:
    async def edit(proj: Any = None) -> None:
        data = await form_dialog(
            "Project",
            [
                ("name", "Name *", "text", proj.name if proj else ""),
                ("description", "Description", "textarea", proj.description if proj else ""),
                ("url", "URL", "text", proj.url if proj else ""),
                ("start", "Start (DD/MM/YYYY)", "month", proj.start_month if proj else ""),
                ("end", "End (DD/MM/YYYY)", "month", proj.end_month if proj else ""),
            ],
        )
        if data is None:
            return

        def action() -> None:
            doc = ProjectDoc(**data)
            with ctx.db.session() as s:
                profile_service.save_project(s, doc, proj.id if proj else None)

        _run(action, refresh)

    with _section_header(
        "Projects & other",
        "sym_r_rocket_launch",
        "Side projects, talks, volunteering and awards",
        tone="violet",
    ):
        ui.button(
            "Other achievement",
            icon="sym_r_add",
            on_click=lambda: _edit_achievement(ctx, refresh),
        ).props("outline")
        ui.button("Add project", icon="sym_r_add", on_click=lambda: edit()).props("color=primary")
    if profile is None:
        return
    for proj in profile.projects:
        with ui.card().classes("w-full"):
            with ui.row().classes("w-full items-start justify-between no-wrap"):
                _item_title(proj.name, proj.url)
                with ui.row().classes("gap-0 no-wrap"):
                    icon_button("sym_r_edit", lambda p=proj: edit(p), "Edit project")
                    icon_button(
                        "sym_r_delete",
                        lambda p=proj: _delete(ctx, "project", p.id, refresh),
                        "Delete project",
                        danger=True,
                    )
            if proj.description:
                ui.label(proj.description).classes("muted text-sm")
            for a in proj.achievements:
                _achievement_row(ctx, a, refresh)
            ui.button(
                "Add achievement",
                icon="sym_r_add",
                on_click=lambda p=proj: _edit_achievement(ctx, refresh, project_id=p.id),
            ).props("flat dense color=primary")
    standalone = [
        a for a in profile.achievements if a.experience_id is None and a.project_id is None
    ]
    if standalone:
        with ui.card().classes("w-full"):
            _item_title("Other achievements", "Talks, volunteering, awards…")
            for a in standalone:
                _achievement_row(ctx, a, refresh)


# --------------------------------------------------------------------------- skills


def _skills(ctx: AppContext, profile: Profile | None, refresh: Callable[[], Any]) -> None:
    async def edit(skill: Any = None) -> None:
        data = await form_dialog(
            "Skill",
            [
                ("name", "Name *", "text", skill.name if skill else ""),
                ("category", "Category", "select:categories", skill.category if skill else None),
                ("level", "Level", "select:levels", skill.level if skill else None),
                ("years", "Years", "number", skill.years if skill else None),
                (
                    "aliases",
                    "Other spellings (e.g. k8s)",
                    "chips",
                    skill.alias_names if skill else [],
                ),
            ],
            extra={
                "categories": ["language", "framework", "tool", "platform", "domain", "soft"],
                "levels": ["basic", "intermediate", "advanced", "expert"],
            },
        )
        if data is None:
            return

        def action() -> None:
            doc = SkillDoc(**{**data, "aliases": data["aliases"] or []})
            with ctx.db.session() as s:
                profile_service.save_skill(s, doc, skill.id if skill else None)

        _run(action, refresh)

    with _section_header(
        "Skills", "sym_r_bolt", "Click a skill to edit it; remove it with the ×", tone="teal"
    ):
        ui.button("Add skill", icon="sym_r_add", on_click=lambda: edit()).props("color=primary")
    if profile is None:
        return
    with ui.card().classes("w-full"), ui.row().classes("w-full gap-2"):
        for skill in profile.skills:
            label = skill.name + (f" · {skill.level}" if skill.level else "")
            label += f" · {skill.years:g}y" if skill.years is not None else ""
            with ui.chip(label, removable=True).props("clickable") as chip:
                if skill.alias_names:
                    ui.tooltip("Also: " + ", ".join(skill.alias_names))
            chip.on_click(lambda sk=skill: edit(sk))
            chip.on("remove", lambda _, sk=skill: _delete(ctx, "skill", sk.id, refresh))


# --------------------------------------------------------------------------- education & languages


def _education(ctx: AppContext, profile: Profile | None, refresh: Callable[[], Any]) -> None:
    async def edit(ed: Any = None) -> None:
        data = await form_dialog(
            "Education",
            [
                ("institution", "Institution *", "text", ed.institution if ed else ""),
                ("degree", "Degree", "text", ed.degree if ed else ""),
                ("field", "Field", "text", ed.field if ed else ""),
                ("start", "Start (DD/MM/YYYY)", "month", ed.start_month if ed else ""),
                ("end", "End (DD/MM/YYYY)", "month", ed.end_month if ed else ""),
                ("notes", "Notes", "textarea", ed.notes if ed else ""),
            ],
        )
        if data is None:
            return

        def action() -> None:
            doc = EducationDoc(**data)
            with ctx.db.session() as s:
                profile_service.save_education(s, doc, ed.id if ed else None)

        _run(action, refresh)

    async def edit_lang(lang: Any = None) -> None:
        data = await form_dialog(
            "Language",
            [
                ("language", "Language *", "text", lang.language if lang else ""),
                ("proficiency", "Level (A1–C2, native)", "text", lang.proficiency if lang else ""),
            ],
        )
        if data is None:
            return

        def action() -> None:
            doc = LanguageDoc(**data)
            with ctx.db.session() as s:
                profile_service.save_language(s, doc, lang.id if lang else None)

        _run(action, refresh)

    with ui.card().classes("w-full"):
        with card_header("Education", "sym_r_school", "Degrees, courses and certificates"):
            ui.button("Add education", icon="sym_r_add", on_click=lambda: edit()).props(
                "flat color=primary"
            )
        if profile is not None:
            for ed in profile.education:
                with ui.row().classes("list-row w-full items-center justify-between no-wrap"):
                    _item_title(
                        " ".join(x for x in (ed.degree, ed.field) if x) or ed.institution,
                        f"{ed.institution} · {format_partial_date(ed.start_month) or '?'} – "
                        f"{format_partial_date(ed.end_month) or 'present'}",
                    )
                    with ui.row().classes("gap-0 no-wrap"):
                        icon_button("sym_r_edit", lambda e=ed: edit(e), "Edit")
                        icon_button(
                            "sym_r_delete",
                            lambda e=ed: _delete(ctx, "education", e.id, refresh),
                            "Delete",
                            danger=True,
                        )
    with ui.card().classes("w-full"):
        with card_header("Languages", "sym_r_translate", "Spoken languages and level", tone="sky"):
            ui.button("Add language", icon="sym_r_add", on_click=lambda: edit_lang()).props(
                "flat color=primary"
            )
        if profile is not None:
            for lang in profile.languages:
                with ui.row().classes("list-row w-full items-center justify-between no-wrap"):
                    with ui.row().classes("items-center gap-2"):
                        ui.label(lang.language).classes("font-semibold")
                        pill(lang.proficiency or "–", "sky")
                    with ui.row().classes("gap-0 no-wrap"):
                        icon_button("sym_r_edit", lambda x=lang: edit_lang(x), "Edit")
                        icon_button(
                            "sym_r_delete",
                            lambda x=lang: _delete(ctx, "language", x.id, refresh),
                            "Delete",
                            danger=True,
                        )


# --------------------------------------------------------------------------- references


def _copy(text: str, what: str) -> None:
    ui.clipboard.write(text)
    ui.notify(f"{what} copied.", type="positive", timeout=1500)


def _references(ctx: AppContext, profile: Profile | None, refresh: Callable[[], Any]) -> None:
    async def edit(ref: Any = None) -> None:
        data = await form_dialog(
            "Reference",
            [
                ("name", "Name *", "text", ref.name if ref else ""),
                ("job_title", "Work title", "text", ref.job_title if ref else ""),
                ("company", "Company", "text", ref.company if ref else ""),
                ("email", "Email", "text", ref.email if ref else ""),
                ("phone", "Phone", "text", ref.phone if ref else ""),
                (
                    "relation",
                    "How they know you (e.g. former manager)",
                    "text",
                    ref.relation if ref else "",
                ),
            ],
        )
        if data is None:
            return

        def action() -> None:
            doc = ReferenceDoc(**data)
            with ctx.db.session() as s:
                profile_service.save_reference(s, doc, ref.id if ref else None)

        _run(action, refresh)

    with _section_header(
        "References",
        "sym_r_contacts",
        "People who can vouch for you. Copy their details into application forms — "
        "never used in letters or sent to a language model.",
        tone="amber",
    ):
        ui.button("Add reference", icon="sym_r_add", on_click=lambda: edit()).props(
            "color=primary"
        ).mark("add-reference")
    if profile is None or not profile.references:
        ui.label("No references yet.").classes("muted")
        return
    for ref in profile.references:
        doc = profile_service.reference_doc(ref)
        with ui.card().classes("w-full").mark("reference-card"):
            with ui.row().classes("w-full items-start justify-between no-wrap"):
                _item_title(ref.name, ref.relation)
                with ui.row().classes("gap-1 no-wrap items-center"):
                    ui.button(
                        "Copy all",
                        icon="sym_r_content_copy",
                        on_click=lambda d=doc: _copy(d.as_text(), "Reference"),
                    ).props("flat dense color=primary").mark("copy-reference")
                    icon_button("sym_r_edit", lambda r=ref: edit(r), "Edit reference")
                    icon_button(
                        "sym_r_delete",
                        lambda r=ref: _delete(ctx, "reference", r.id, refresh),
                        "Delete reference",
                        danger=True,
                    )
            for label, value in (
                ("Name", ref.name),
                ("Work title", ref.job_title),
                ("Company", ref.company),
                ("Email", ref.email),
                ("Phone", ref.phone),
            ):
                if not value:
                    continue
                with ui.row().classes("list-row w-full items-center justify-between no-wrap"):
                    with ui.row().classes("items-center gap-3 no-wrap"):
                        ui.label(label).classes("subtle text-xs w-24 shrink-0")
                        ui.label(value).classes("text-sm break-all")
                    icon_button(
                        "sym_r_content_copy",
                        lambda v=value, lb=label: _copy(v, lb),
                        f"Copy {label.lower()}",
                    )


# --------------------------------------------------------------------------- preferences


def _preferences(ctx: AppContext, profile: Profile | None, refresh: Callable[[], Any]) -> None:
    prefs = profile.preferences if profile else None
    with ui.card().classes("w-full"):
        card_header("Letter preferences", "sym_r_tune", "Defaults used when you generate a letter")
        with ui.element("div").classes("form-grid"):
            tone = ui.select(
                [t.value for t in Tone],
                label="Default tone",
                value=prefs.default_tone if prefs else Tone.PROFESSIONAL.value,
            )
            length = ui.select(
                [x.value for x in Length],
                label="Default length",
                value=prefs.default_length if prefs else Length.STANDARD.value,
            )
            gaps = ui.select(
                {
                    GapHandling.HONEST_SENTENCE.value: "Write an honest sentence",
                    GapHandling.PLACEHOLDER.value: "Insert a [[placeholder]]",
                    GapHandling.OMIT.value: "Leave gaps out (still in the report)",
                },
                label="Requirements you don't meet",
                value=prefs.gap_handling if prefs else GapHandling.HONEST_SENTENCE.value,
            )
            ui.select({"en": "English"}, value="en", label="Letter language")
            signature = ui.input(
                "Signature (name under the letter)", value=(prefs.signature if prefs else "") or ""
            )

        def save() -> None:
            def action() -> None:
                doc = PreferencesDoc(
                    tone=Tone(tone.value),
                    length=Length(length.value),
                    gap_handling=GapHandling(gaps.value),
                    signature=blank_to_none(signature.value),
                )
                with ctx.db.session() as s:
                    profile_service.save_preferences(s, doc)

            _run(action, refresh)

        with ui.row().classes("w-full justify-end"):
            ui.button("Save preferences", icon="sym_r_check", on_click=save).props("color=primary")


# --------------------------------------------------------------------------- YAML


def _yaml(ctx: AppContext, profile: Profile | None, refresh: Callable[[], Any]) -> None:
    card = ui.card().classes("w-full")
    with card:
        card_header(
            "Import / export",
            "sym_r_data_object",
            "Edit the whole profile as YAML, or import a file. Importing REPLACES the stored "
            "profile. Keep your real YAML file outside the repository.",
            tone="slate",
        )
    with ctx.db.session() as s:
        current = profile_service.export_profile_yaml(s) if profile else ""
    with card:
        editor = (
            ui.codemirror(current, language="YAML", theme="tokyoNightStorm")
            .classes("w-full h-96")
            .mark("yaml-editor")
        )
        errors = ui.column().classes("w-full gap-1")

    def show_errors(errs: list[str]) -> None:
        errors.clear()
        with errors:
            for e in errs:
                with ui.row().classes("items-center gap-2 no-wrap"):
                    ui.icon("sym_r_error").classes("text-tone-rose")
                    ui.label(e).classes("text-tone-rose text-sm")

    def validate() -> bool:
        try:
            profile_service.parse_profile_yaml(editor.value)
        except ProfileImportError as exc:
            show_errors(exc.errors)
            return False
        show_errors([])
        ui.notify("YAML is valid.", type="positive")
        return True

    async def do_import(text: str | None = None) -> None:
        if text is not None:
            editor.value = text
        if not validate():
            return
        if profile and not await confirm(
            "Replace profile?", "Importing replaces your stored profile.", ok="Replace", danger=True
        ):
            return
        with ctx.db.session() as s:
            profile_service.import_profile_yaml(s, editor.value)
        ui.notify("Profile imported.", type="positive")
        refresh()

    async def load_example() -> None:
        text = (examples_dir() / "example_profile.yaml").read_text(encoding="utf-8")
        await do_import(text)

    async def on_upload(e: Any) -> None:
        await do_import(await e.file.text())

    with card, ui.row().classes("w-full items-center gap-2"):
        ui.button(
            "Import (replace profile)", icon="sym_r_upload", on_click=lambda: do_import()
        ).props("color=primary").mark("yaml-import")
        ui.button("Validate", icon="sym_r_rule", on_click=validate).props("outline")
        ui.space()
        ui.button(
            "Download YAML",
            icon="sym_r_download",
            on_click=lambda: ui.download.content(editor.value, "profile.yaml"),
        ).props("flat color=grey-4")
        ui.button("Load fictional example", icon="sym_r_science", on_click=load_example).props(
            "flat color=grey-4"
        )
    with card:
        ui.upload(label="Import a .yaml file", on_upload=on_upload, auto_upload=True).props(
            "accept=.yaml,.yml flat"
        ).classes("w-full")
