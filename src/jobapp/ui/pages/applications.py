"""Applications list: search, status filter, sort, CSV export."""

from __future__ import annotations

from datetime import date
from typing import Any

from nicegui import ui

from jobapp.app_context import AppContext
from jobapp.domain.status import ALL_STATUS_VALUES
from jobapp.services import application_service, reminders
from jobapp.services.csv_export import write_applications_csv
from jobapp.services.settings_service import load_settings
from jobapp.ui.components.common import STATUS_TONES, empty_state, fmt_date, page_header

SORTS = {
    "date_found_desc": "Date found (newest)",
    "date_found_asc": "Date found (oldest)",
    "date_applied_desc": "Date applied (newest)",
    "date_applied_asc": "Date applied (oldest)",
    "updated_desc": "Last updated",
    "company_asc": "Company (A–Z)",
}

COLUMNS = [
    {"name": "company", "label": "Company", "field": "company", "align": "left"},
    {"name": "job_title", "label": "Job title", "field": "job_title", "align": "left"},
    {"name": "status", "label": "Status", "field": "status", "align": "left"},
    {"name": "location", "label": "Location", "field": "location", "align": "left"},
    {"name": "date_found", "label": "Found", "field": "date_found"},
    {"name": "date_applied", "label": "Applied", "field": "date_applied"},
    {"name": "deadline", "label": "Deadline", "field": "deadline"},
]

STATUS_SLOT = r"""
<q-td :props="props">
  <div class="row items-center no-wrap" style="gap:6px">
    <span :class="'pill tone-' + props.row.tone">{{ props.value }}</span>
    <q-icon v-if="props.row.stale" name="sym_r_alarm" size="18px" class="text-tone-amber">
      <q-tooltip>No update for {{ props.row.idle_days }} days: follow up?</q-tooltip>
    </q-icon>
  </div>
</q-td>
"""
COMPANY_SLOT = r"""
<q-td :props="props"><span class="cell-strong">{{ props.value }}</span></q-td>
"""
MUTED_SLOT = r"""
<q-td :props="props"><span class="cell-muted">{{ props.value || '—' }}</span></q-td>
"""


def page(ctx: AppContext) -> None:
    state: dict[str, Any] = {"search": "", "statuses": [], "sort": "date_found_desc"}

    with page_header("Applications", "Every role you have found, applied for or closed."):
        ui.button("Export CSV", icon="sym_r_download", on_click=lambda: _export(ctx, state)).props(
            "outline"
        )
        ui.button(
            "New application",
            icon="sym_r_add",
            on_click=lambda: ui.navigate.to("/applications/new"),
        ).props("color=primary")

    with ui.row().classes("w-full items-center gap-3"):
        search = (
            ui.input(
                placeholder="Search company, title or location…",
                on_change=lambda e: _set(state, "search", e.value),
            )
            .props("clearable debounce=300")
            .classes("grow min-w-[16rem]")
            .mark("search")
        )
        with search.add_slot("prepend"):
            ui.icon("sym_r_search")
        ui.select(
            list(ALL_STATUS_VALUES),
            label="Status",
            multiple=True,
            on_change=lambda e: _set(state, "statuses", e.value or []),
        ).props("use-chips clearable").classes("w-72").mark("status-filter")
        ui.select(
            SORTS,
            label="Sort by",
            value="date_found_desc",
            on_change=lambda e: _set(state, "sort", e.value),
        ).classes("w-56")

    @ui.refreshable
    def table() -> None:
        rows = _rows(ctx, state)
        if not rows and not state["search"] and not state["statuses"]:
            empty_state(
                "No applications yet",
                "Add your first application",
                "/applications/new",
                icon="sym_r_work",
            )
            return
        t = ui.table(columns=COLUMNS, rows=rows, row_key="id", pagination=25).classes("w-full")
        t.add_slot("body-cell-status", STATUS_SLOT)
        t.add_slot("body-cell-company", COMPANY_SLOT)
        for name in ("location", "date_found", "date_applied", "deadline"):
            t.add_slot(f"body-cell-{name}", MUTED_SLOT)
        t.props("flat")
        t.classes("cursor-pointer")
        t.on("rowClick", lambda e: ui.navigate.to(f"/applications/{e.args[1]['id']}"))
        t.mark("applications-table")
        ui.label(f"{len(rows)} application(s)").classes("subtle text-xs")

    state["refresh"] = table.refresh
    table()


def _set(state: dict[str, Any], key: str, value: Any) -> None:
    state[key] = value
    state["refresh"]()


def _rows(ctx: AppContext, state: dict[str, Any]) -> list[dict[str, Any]]:
    with ctx.db.session() as s:
        days = load_settings(s).reminder_days
        apps = application_service.list_applications(
            s, search=state["search"], statuses=state["statuses"], sort=state["sort"]
        )
        return [
            {
                "id": a.id,
                "company": a.company,
                "job_title": a.job_title,
                "status": a.status,
                "tone": STATUS_TONES.get(a.status, "slate"),
                "location": a.location or "",
                "date_found": fmt_date(a.date_found),
                "date_applied": fmt_date(a.date_applied),
                "deadline": fmt_date(a.deadline),
                "stale": reminders.is_stale(a, days),
                "idle_days": reminders.days_since_activity(a),
            }
            for a in apps
        ]


def _export(ctx: AppContext, state: dict[str, Any]) -> None:
    with ctx.db.session() as s:
        apps = application_service.list_applications(
            s, search=state["search"], statuses=state["statuses"], sort=state["sort"]
        )
        path = write_applications_csv(
            apps, ctx.paths.exports / f"applications_{date.today().isoformat()}.csv"
        )
    ui.download.file(path)
    ui.notify(f"Saved {path}", type="positive")
