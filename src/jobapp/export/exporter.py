"""Export a letter version in one of the supported formats."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Literal

from jobapp.export.docx_export import write_docx
from jobapp.export.pdf_export import write_pdf
from jobapp.export.text_export import write_markdown, write_text
from jobapp.generation.validator import PLACEHOLDER_RE

ExportFormat = Literal["docx", "pdf", "md", "txt"]
FORMATS: tuple[ExportFormat, ...] = ("docx", "pdf", "md", "txt")

_WINDOWS_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)$", re.IGNORECASE)


def safe_filename_part(value: str | None, max_len: int = 40) -> str:
    text = (value or "").strip()
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text)
    text = re.sub(r"\s+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip(".-_ ")
    text = text[:max_len].rstrip(".-_ ")
    if not text or _WINDOWS_RESERVED.match(text):
        text = f"_{text}" if text else "untitled"
    return text


def export_filename(
    company: str | None, title: str | None, version_no: int, fmt: ExportFormat, day: date
) -> str:
    return (
        f"{day.isoformat()}_{safe_filename_part(company)}_{safe_filename_part(title)}"
        f"_v{version_no}.{fmt}"
    )


def remaining_placeholders(text: str) -> list[str]:
    return [p.strip() for p in PLACEHOLDER_RE.findall(text)]


def export_letter(
    text: str,
    fmt: ExportFormat,
    directory: Path,
    *,
    company: str | None,
    title: str | None,
    version_no: int,
    day: date | None = None,
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / export_filename(company, title, version_no, fmt, day or date.today())
    doc_title = " – ".join(x for x in (company, title) if x) or "Cover letter"
    if fmt == "docx":
        return write_docx(text, path, title=doc_title)
    if fmt == "pdf":
        return write_pdf(text, path, title=doc_title)
    if fmt == "md":
        return write_markdown(text, path)
    if fmt == "txt":
        return write_text(text, path)
    raise ValueError(f"Unsupported format {fmt!r}")
