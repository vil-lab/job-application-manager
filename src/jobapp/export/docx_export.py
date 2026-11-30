"""DOCX export with python-docx."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.shared import Pt


def write_docx(text: str, path: Path, *, title: str | None = None) -> Path:
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    if title:
        document.core_properties.title = title
    document.core_properties.author = ""
    for block in text.strip().replace("\r\n", "\n").split("\n\n"):
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(10)
        lines = block.split("\n")
        for i, line in enumerate(lines):
            run = paragraph.add_run(line)
            if i < len(lines) - 1:
                run.add_break()
    document.save(str(path))
    return path
