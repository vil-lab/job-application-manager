"""PDF export with reportlab and a bundled Unicode font (DejaVu Sans)."""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate

FONT_DIR = Path(__file__).resolve().parent / "fonts"
FONT_NAME = "DejaVuSans"


def _register_font() -> str:
    if FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return FONT_NAME
    font_file = FONT_DIR / "DejaVuSans.ttf"
    if font_file.exists():
        pdfmetrics.registerFont(TTFont(FONT_NAME, str(font_file)))
        return FONT_NAME
    return "Helvetica"  # fallback: Latin-1 only


def write_pdf(text: str, path: Path, *, title: str | None = None) -> Path:
    font = _register_font()
    style = ParagraphStyle("letter", fontName=font, fontSize=11, leading=15, spaceAfter=10)
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=25 * mm,
        rightMargin=25 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
        title=title or "Cover letter",
        author="",
    )
    story = []
    for block in text.strip().replace("\r\n", "\n").split("\n\n"):
        html = "<br/>".join(escape(line) for line in block.split("\n"))
        story.append(Paragraph(html, style))
    doc.build(story)
    return path
