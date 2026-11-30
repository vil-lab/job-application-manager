"""Dashboard: counts per status, applications per week, response rate, follow-ups."""

from __future__ import annotations

from nicegui import ui

from jobapp.app_context import AppContext
from jobapp.domain.status import ApplicationStatus
from jobapp.services import application_service, profile_service, reminders, stats
from jobapp.services.settings_service import load_settings
from jobapp.ui.components.common import (
    STATUS_TONES,
    callout,
    card_header,
    empty_state,
    page_header,
    pill,
)
from jobapp.ui.theme import BORDER, FONT_STACK, PRIMARY, SUBTLE, SURFACE_3, TEXT, TONES


def _pct(value: float | None) -> str:
    return "–" if value is None else f"{value * 100:.0f}%"


def _stat(
    label: str, value: str, icon: str, tone: str, hint: str, marker: str | None = None
) -> None:
    with ui.card().classes("w-full gap-3"):
        with ui.row().classes("w-full items-center justify-between no-wrap"):
            ui.label(label).classes("muted text-sm font-medium")
            with ui.element("div").classes(f"icon-tile tone-{tone}"):
                ui.icon(icon)
        number = ui.label(value).classes("stat-value")
        if marker:
            number.mark(marker)
        ui.label(hint).classes("subtle text-xs")


def page(ctx: AppContext) -> None:
    with ctx.db.session() as s:
        settings = load_settings(s)
        data = stats.dashboard_stats(s)
        stale = reminders.stale_applications(s, settings.reminder_days)
        stale_rows = [
            (a.id, a.company, a.job_title, reminders.days_since_activity(a)) for a in stale
        ]
        problems = profile_service.readiness_problems(profile_service.get_profile(s))

    page_header("Dashboard", "Your job search at a glance.")

    if problems:
        with callout("Finish your profile to generate letters", "warning", "sym_r_person_alert"):
            for p in problems:
                ui.label(p).classes("muted text-sm")
            ui.button(
                "Open profile",
                icon="sym_r_arrow_forward",
                on_click=lambda: ui.navigate.to("/profile"),
            ).props("flat dense color=warning").classes("mt-1 -ml-2")

    if data.total == 0:
        empty_state(
            "No applications yet",
            "Add your first application",
            "/applications/new",
            icon="sym_r_work",
            hint="Paste a job posting and jobapp extracts the role, requirements and tech stack.",
        )
        return

    active = (
        data.total
        - data.counts_by_status[ApplicationStatus.CLOSED_HIRED.value]
        - (data.counts_by_status[ApplicationStatus.CLOSED_REJECTED.value])
    )
    with ui.element("div").classes("kpi-grid"):
        _stat(
            "Total applications",
            str(data.total),
            "sym_r_work",
            "primary",
            f"{active} still open",
            marker="stat-total",
        )
        _stat(
            "Response rate",
            _pct(data.response_rate),
            "sym_r_mark_email_unread",
            "sky",
            f"{data.responded} of {data.ever_applied} applications answered",
        )
        _stat(
            "Interviews",
            str(data.interviews),
            "sym_r_forum",
            "violet",
            "reached the interview stage",
        )
        _stat(
            "Rejections",
            str(data.rejections),
            "sym_r_trending_down",
            "rose",
            f"rejection rate {_pct(data.rejection_rate)}",
        )

    with ui.card().classes("w-full"):
        card_header("Pipeline", "sym_r_conversion_path", "Where every application stands")
        with ui.element("div").classes("pipeline-bar"):
            for status in ApplicationStatus:
                count = data.counts_by_status[status.value]
                if count:
                    tone = STATUS_TONES[status.value]
                    with ui.element("div").classes(f"bg-tone-{tone}").style(f"flex:{count}"):
                        ui.tooltip(f"{status.value}: {count}")
        with ui.element("div").classes("legend-grid"):
            for status in ApplicationStatus:
                tone = STATUS_TONES[status.value]
                with ui.element("div").classes("legend-item"):
                    ui.element("span").classes(f"dot bg-tone-{tone}")
                    ui.label(status.value).classes("muted text-sm grow")
                    ui.label(str(data.counts_by_status[status.value])).classes(
                        "font-bold text-base"
                    ).mark(f"stat-{status.name.lower()}")

    with ui.element("div").classes("split-grid"):
        with ui.card().classes("w-full"):
            card_header(
                "Weekly activity",
                "sym_r_bar_chart",
                f"Applications sent per week · last {data.weeks} weeks",
                tone="sky",
            )
            ui.echart(_chart_options(data.per_week)).classes("w-full h-64")

        with ui.card().classes("w-full"):
            card_header(
                "Follow-ups",
                "sym_r_notifications",
                f"'Applied' with no update for {settings.reminder_days}+ days",
                tone="amber",
            )
            if not stale_rows:
                with ui.column().classes("w-full items-center py-6 gap-2"):
                    ui.icon("sym_r_task_alt").classes("text-tone-mint").style("font-size:32px")
                    ui.label("You're all caught up.").classes("muted text-sm")
            for app_id, company, title, days in stale_rows:
                with ui.column().classes("list-row w-full gap-1").mark("stale-row"):
                    with ui.row().classes("w-full items-center justify-between no-wrap gap-2"):
                        ui.link(company, f"/applications/{app_id}").classes("font-semibold")
                        pill(f"{days} days", "amber")
                    ui.label(title).classes("muted text-xs")
                    ui.button(
                        "Mark followed up",
                        icon="sym_r_check",
                        on_click=lambda _, i=app_id: _followed_up(ctx, i),
                    ).props("flat dense size=sm color=primary").classes("-ml-1 mt-1")


def _chart_options(per_week: list[tuple[str, int]]) -> dict[str, object]:
    return {
        "backgroundColor": "transparent",
        "textStyle": {"fontFamily": FONT_STACK},
        "xAxis": {
            "type": "category",
            "data": [w for w, _ in per_week],
            "axisLine": {"lineStyle": {"color": BORDER}},
            "axisTick": {"show": False},
            "axisLabel": {"color": SUBTLE, "fontSize": 11},
        },
        "yAxis": {
            "type": "value",
            "minInterval": 1,
            "splitLine": {"lineStyle": {"color": "rgba(255,255,255,0.05)"}},
            "axisLabel": {"color": SUBTLE, "fontSize": 11},
        },
        "series": [
            {
                "type": "bar",
                "data": [n for _, n in per_week],
                "barMaxWidth": 26,
                "itemStyle": {
                    "borderRadius": [6, 6, 2, 2],
                    "color": {
                        "type": "linear",
                        "x": 0,
                        "y": 0,
                        "x2": 0,
                        "y2": 1,
                        "colorStops": [
                            {"offset": 0, "color": PRIMARY},
                            {"offset": 1, "color": TONES["violet"] + "55"},
                        ],
                    },
                },
            }
        ],
        "tooltip": {
            "trigger": "axis",
            "backgroundColor": SURFACE_3,
            "borderColor": "rgba(255,255,255,0.12)",
            "textStyle": {"color": TEXT},
            "axisPointer": {"type": "shadow", "shadowStyle": {"color": "rgba(255,255,255,0.03)"}},
        },
        "grid": {"left": 30, "right": 8, "top": 16, "bottom": 28},
    }


def _followed_up(ctx: AppContext, app_id: int) -> None:
    with ctx.db.session() as s:
        application_service.mark_followed_up(s, app_id)
    ui.notify("Follow-up recorded.", type="positive")
    ui.navigate.reload()
