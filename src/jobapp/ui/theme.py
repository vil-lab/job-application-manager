"""Dark, soft-toned visual theme: palette, bundled fonts, global CSS and component defaults.

Everything is served locally (fonts and stylesheet in ./static) so the UI never calls out to a CDN.
"""

from __future__ import annotations

from pathlib import Path

from nicegui import app, ui

STATIC_URL = "/jobapp-static"
STATIC_DIR = Path(__file__).parent / "static"

FONT_STACK = "'Plus Jakarta Sans', 'Segoe UI', system-ui, -apple-system, sans-serif"

# Soft, low-saturation colours tuned for a dark background. The stylesheet (static/theme.css)
# uses the same palette; these constants feed Quasar brand colours and the dashboard chart.
BG = "#0e1016"
SURFACE = "#151821"
SURFACE_2 = "#1b1f2a"
SURFACE_3 = "#242938"
TEXT = "#e7e9ef"
MUTED = "#9ba3b4"
SUBTLE = "#6b7385"
BORDER = "rgba(255, 255, 255, 0.07)"
PRIMARY = "#949ffa"

TONES = {
    "primary": PRIMARY,
    "slate": "#a7b0c4",
    "sky": "#86c2f2",
    "violet": "#bba6f7",
    "mint": "#86dcb0",
    "rose": "#f2a1a8",
    "amber": "#f1c98c",
    "teal": "#7fd6cf",
}


def _register_static_files() -> None:
    if not any(getattr(route, "path", None) == STATIC_URL for route in app.routes):
        app.add_static_files(STATIC_URL, STATIC_DIR)


def apply_theme() -> None:
    """Apply the dark theme to the current page. Safe to call on every page build."""
    _register_static_files()
    ui.dark_mode(True)
    ui.colors(
        primary=PRIMARY,
        secondary=TONES["teal"],
        accent=TONES["violet"],
        dark=SURFACE,
        dark_page=BG,
        positive=TONES["mint"],
        negative=TONES["rose"],
        info=TONES["sky"],
        warning=TONES["amber"],
    )
    ui.add_css(STATIC_DIR / "theme.css")
    ui.button.default_props("unelevated no-caps")
    for field in (ui.input, ui.textarea, ui.select, ui.number, ui.input_chips, ui.date_input):
        field.default_props("outlined dense")
    ui.tabs.default_props("no-caps inline-label active-color=primary indicator-color=primary")
