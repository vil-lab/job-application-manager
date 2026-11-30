"""NiceGUI application: sidebar layout with privacy badge, client-side routing."""

from __future__ import annotations

import socket
from collections.abc import Callable

from nicegui import app, ui

from jobapp.app_context import AppContext
from jobapp.ui.components.common import pill, provider_badge
from jobapp.ui.pages import (
    application_detail,
    applications,
    dashboard,
    new_application,
    profile,
    settings,
)
from jobapp.ui.theme import apply_theme

NAV = [
    ("Dashboard", "/", "sym_r_space_dashboard"),
    ("Applications", "/applications", "sym_r_work"),
    ("Profile", "/profile", "sym_r_person"),
    ("Settings", "/settings", "sym_r_tune"),
]
NEW_APPLICATION = "/applications/new"


def active_nav(path: str) -> str | None:
    """The NAV target to highlight for a route (None for the 'new application' screen)."""
    path = path.split("?", 1)[0].rstrip("/") or "/"
    if path == NEW_APPLICATION:
        return None
    for _, target, _ in NAV:
        if target != "/" and (path == target or path.startswith(target + "/")):
            return target
    return "/" if path == "/" else None


def build_root(ctx: AppContext) -> Callable[[], None]:
    def root() -> None:
        ui.page_title("jobapp" + (" (demo)" if ctx.demo else ""))
        apply_theme()

        @ui.refreshable
        def badge() -> None:
            provider_badge(ctx)

        def brand() -> None:
            with ui.row().classes("brand no-wrap"):
                with ui.element("div").classes("brand-mark"):
                    ui.icon("sym_r_work_history").style("font-size:19px")
                ui.label("jobapp").classes("brand-name")

        links: dict[str, ui.link] = {}
        drawer = (
            ui.left_drawer(value=None)
            .classes("app-drawer px-4 py-5 gap-1")
            .props("width=248 breakpoint=1023")
        )
        # On narrow screens the drawer overlays the page, so close it after navigating.
        close_on_mobile = (
            f"() => {{ if (window.innerWidth <= 1023) runMethod({drawer.id}, 'hide', []); }}"
        )
        with drawer:
            brand()
            ui.button(
                "New application",
                icon="sym_r_add",
                on_click=lambda: ui.navigate.to(NEW_APPLICATION),
            ).classes("w-full mt-6 mb-4").props("color=primary").on(
                "click", js_handler=close_on_mobile
            )
            ui.label("Menu").classes("eyebrow px-3 mb-1")
            for label, target, icon in NAV:
                with ui.link(target=target).classes("nav-item") as link:
                    ui.icon(icon)
                    ui.label(label)
                link.on("click", js_handler=close_on_mobile)
                links[target] = link
            ui.space()
            with ui.column().classes("gap-2 px-1"):
                ui.label("Privacy").classes("eyebrow")
                badge()
                if ctx.demo:
                    pill("Demo data", "amber", icon="sym_r_science")

        with (
            ui.header().classes("mobile-bar lt-md items-center justify-between px-3 py-2"),
            ui.row().classes("items-center gap-1 no-wrap"),
        ):
            ui.button(icon="sym_r_menu", on_click=drawer.toggle).props(
                "flat round dense color=grey-4"
            )
            brand()

        def highlight(path: str) -> None:
            current = active_nav(path)
            for target, link in links.items():
                if target == current:
                    link.classes(add="active")
                else:
                    link.classes(remove="active")

        router = ui.context.client.sub_pages_router
        router.on_path_changed(highlight)
        highlight(router.current_path)

        data = {"ctx": ctx, "refresh_badge": badge.refresh}
        with ui.column().classes("page-shell"):
            ui.sub_pages(
                {
                    "/": dashboard.page,
                    "/applications": applications.page,
                    NEW_APPLICATION: new_application.page,
                    "/applications/{app_id}": application_detail.page,
                    "/profile": profile.page,
                    "/settings": settings.page,
                },
                data=data,
            ).classes("w-full")

    return root


def find_free_port(start: int = 8080, end: int = 8099) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise OSError(f"No free port between {start} and {end}. Use --port to choose one.")


def run_ui(ctx: AppContext, *, port: int = 8080, native: bool = False, show: bool = True) -> None:
    app.on_shutdown(ctx.db.dispose)
    print(
        f"\n  jobapp is running at http://127.0.0.1:{port}"
        + (" (demo data)" if ctx.demo else "")
        + f"\n  Data folder: {ctx.paths.root}"
        + "\n  Keep this window open while you use the app. Close it (or press Ctrl+C) to quit.\n",
        flush=True,
    )
    ui.run(
        build_root(ctx),
        host="127.0.0.1",
        port=port,
        title="jobapp",
        native=native,
        show=show,
        reload=False,
        favicon="📋",
        storage_secret=None,
    )
