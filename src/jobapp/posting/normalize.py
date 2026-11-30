"""Clean pasted postings: strip HTML, trim boilerplate, cap length, detect language."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

MAX_POSTING_CHARS = 20_000
MIN_POSTING_CHARS = 150

_BOILERPLATE_PATTERNS = [
    r"equal opportunit(y|ies) employer",
    r"without regard to (race|age|religion|sex)",
    r"regardless of (race|age|religion|gender|sex)",
    r"reasonable accommodations?",
    r"we celebrate diversity",
    r"committed to (creating|building) an? (diverse|inclusive)",
    r"privacy (notice|policy)",
    r"cookie(s)? (policy|settings)",
    r"e-?verify",
]
_BOILERPLATE_RE = re.compile("|".join(_BOILERPLATE_PATTERNS), re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_END_RE = re.compile(r"</(p|div|li|h[1-6]|tr|ul|ol|section|article)\s*>|<br\s*/?>", re.I)
_LI_RE = re.compile(r"<li[^>]*>", re.I)
_HTML_HINT_RE = re.compile(r"</?(p|div|li|ul|br|h[1-6]|span|strong|b|em)\b[^>]*>", re.I)


@dataclass
class NormalizedPosting:
    text: str
    language: str | None = None
    truncated: bool = False
    removed_boilerplate: int = 0
    warnings: list[str] = field(default_factory=list)


def strip_html(raw: str) -> str:
    if not _HTML_HINT_RE.search(raw):
        return html.unescape(raw)
    text = _LI_RE.sub("\n- ", raw)
    text = _BLOCK_END_RE.sub("\n", text)
    text = _TAG_RE.sub("", text)
    return html.unescape(text)


def _clean_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    return "\n".join(out).strip()


def remove_boilerplate(text: str) -> tuple[str, int]:
    kept: list[str] = []
    removed = 0
    for line in text.split("\n"):
        if _BOILERPLATE_RE.search(line) and len(line) > 60:
            removed += 1
            continue
        kept.append(line)
    return "\n".join(kept).strip(), removed


def detect_language(text: str) -> str | None:
    sample = text[:3000]
    if len(sample.strip()) < 40:
        return None
    try:
        from langdetect import DetectorFactory, detect

        DetectorFactory.seed = 0
        return str(detect(sample))
    except Exception:
        return None


def normalize_posting(raw: str, *, max_chars: int = MAX_POSTING_CHARS) -> NormalizedPosting:
    text = _clean_whitespace(strip_html(raw or ""))
    text, removed = remove_boilerplate(text)
    result = NormalizedPosting(text=text, removed_boilerplate=removed)
    if len(text) > max_chars:
        cut = text.rfind("\n", 0, max_chars)
        result.text = text[: cut if cut > max_chars // 2 else max_chars].rstrip()
        result.truncated = True
        result.warnings.append(
            f"The posting is very long; only the first {max_chars:,} characters are used."
        )
    if len(result.text) < MIN_POSTING_CHARS:
        result.warnings.append("The posting is very short. Did you paste the full text?")
    result.language = detect_language(result.text)
    if result.language and result.language != "en":
        result.warnings.append(
            f"The posting looks like it is in '{result.language}'. Letters are generated in "
            "English in this version; check the extracted fields carefully."
        )
    return result
