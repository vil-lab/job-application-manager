"""Plain-text and Markdown export."""

from __future__ import annotations

from pathlib import Path


def to_markdown(text: str, title: str | None = None) -> str:
    body = text.strip().replace("\r\n", "\n")
    # Markdown needs two trailing spaces for hard line breaks inside paragraphs.
    paragraphs = ["  \n".join(p.split("\n")) for p in body.split("\n\n")]
    head = f"# {title}\n\n" if title else ""
    return head + "\n\n".join(paragraphs) + "\n"


def write_text(text: str, path: Path) -> Path:
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path


def write_markdown(text: str, path: Path, title: str | None = None) -> Path:
    path.write_text(to_markdown(text, title), encoding="utf-8")
    return path
