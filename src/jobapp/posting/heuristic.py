"""Offline, rule-based posting parser (used when no LLM is configured or as fallback)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from jobapp.domain.schemas import ParsedPosting
from jobapp.domain.text import TechVocabulary, default_vocabulary

_H = r"^[#*\s]*(?:{})\s*[:\-–—]?\s*$"

REQUIRED_HEADINGS = (
    r"requirements?|qualifications|minimum qualifications|basic qualifications|"
    r"required (skills|qualifications)|what (you|we) (bring|need|expect)|"
    r"what we('re| are) looking for|what you('ll)? need|your profile|about you|you have|"
    r"who you are|must[- ]haves?|skills( (and|&) experience)?|your (skills|experience)|"
    r"the ideal candidate|profile|dein profil|ihr profil|anforderungen|was du mitbringst|"
    r"profil recherché|requisitos|vereisten|functie-eisen"
)
NICE_HEADINGS = (
    r"nice[- ]to[- ]haves?|bonus( points)?|preferred( qualifications| skills)?|pluses|"
    r"(it'?s )?a plus|desirable|good to have|extra credit|"
    r"wünschenswert|von vorteil|pluspunkte|un plus"
)
APPLY_HEADINGS = (
    r"how to apply|application( process)?|to apply|apply( now)?|"
    r"bewerbung|candidature|sollicitatie"
)
OTHER_HEADINGS = (
    r"responsibilities|key responsibilities|what you('ll| will)? do|your (tasks|role|mission)|"
    r"the role|about (us|the company|the role|the team|[A-Z][\w&.\- ]{1,40})|benefits|"
    r"what we offer|we offer|perks|our (tech )?stack|tech stack|compensation|salary|"
    r"deine aufgaben|ihre aufgaben|wir bieten|das bieten wir|location|company"
)

_REQ_RE = re.compile(_H.format(REQUIRED_HEADINGS), re.IGNORECASE)
_NICE_RE = re.compile(_H.format(NICE_HEADINGS), re.IGNORECASE)
_APPLY_RE = re.compile(_H.format(APPLY_HEADINGS), re.IGNORECASE)
_OTHER_RE = re.compile(_H.format(OTHER_HEADINGS), re.IGNORECASE)
_INLINE_HEADING_RE = re.compile(r"^(?P<head>[^:]{2,40}):\s*(?P<rest>.+)$")
_BULLET_RE = re.compile(r"^\s*(?:[-*•·–—▪◦●○■□➤►✓✔]|\d{1,2}[.)])\s+(?P<item>.+)$")
_INLINE_NICE_RE = re.compile(
    r"\((nice to have|a plus|bonus|optional|preferred)\)|\bis a (big )?plus\b|\bwould be a plus\b|"
    r"\bnice to have\b|\bis an advantage\b|\bis a bonus\b",
    re.IGNORECASE,
)
_GENDER_RE = re.compile(r"\s*\((?:[mwfdx]\s*/\s*){1,3}[mwfdx]\)|\s*\(all genders?\)", re.I)
_PAREN_RE = re.compile(r"\s*\([^)]*\)")
_FIELD_RE = {
    "title": re.compile(r"^(?:job ?title|position|role|title|stelle)\s*:\s*(.+)$", re.I),
    "company": re.compile(
        r"^(?:company|employer|organi[sz]ation|unternehmen|firma)\s*:\s*(.+)$", re.I
    ),
    "location": re.compile(r"^(?:location|based in|office|standort|arbeitsort)\s*:\s*(.+)$", re.I),
}
_SEPARATOR_RE = re.compile(r"\s+[—–|·•-]\s+")
_REMOTE_RE = re.compile(r"\b(remote|hybrid|on-?site)\b[^.\n]{0,40}", re.I)

NO_COVER_LETTER_RE = re.compile(
    r"no cover letters?( (is|are))?( needed| required| necessary| please)?|"
    r"cover letters? (is |are )?(not|isn'?t|aren'?t) (required|needed|necessary)|"
    r"without (a )?cover letter|do not (send|include|attach|submit) (a )?cover letter|"
    r"(cv|resume|résumé) only|only (your |a )?(cv|resume|résumé)|"
    r"kein anschreiben|ohne anschreiben",
    re.IGNORECASE,
)
_INSTRUCTION_HINT_RE = re.compile(
    r"cover letter|\bcv\b|resume|résumé|apply (via|through|by|on|at)|send (your|us)|"
    r"application form|deadline|before \d|by \d|motivation|portfolio|anschreiben|lebenslauf",
    re.IGNORECASE,
)


@dataclass
class _Sections:
    required: list[str] = field(default_factory=list)
    nice: list[str] = field(default_factory=list)
    apply: list[str] = field(default_factory=list)


def _classify_heading(line: str) -> str | None:
    if len(line) > 70:
        return None
    if _NICE_RE.match(line):
        return "nice"
    if _REQ_RE.match(line):
        return "required"
    if _APPLY_RE.match(line):
        return "apply"
    if _OTHER_RE.match(line):
        return "other"
    return None


def _split_sections(lines: list[str]) -> _Sections:
    sections = _Sections()
    current: str | None = None
    seen_bullet = False
    for line in lines:
        if not line:
            continue
        heading = _classify_heading(line)
        if heading is None:
            inline = _INLINE_HEADING_RE.match(line)
            inline_kind = _classify_heading(inline.group("head")) if inline else None
            if inline and inline_kind == "apply":
                current = "apply"
                sections.apply.append(inline.group("rest").strip())
                continue
            if inline_kind == "other":
                current = "other"
                continue
        if heading is not None:
            current = heading
            seen_bullet = False
            continue
        bullet = _BULLET_RE.match(line)
        if current in {"required", "nice"} and seen_bullet and not bullet:
            current = None  # a bulleted list ended; trailing prose belongs elsewhere
        if bullet:
            seen_bullet = True
        item = bullet.group("item").strip() if bullet else line
        if current == "required":
            if bullet or len(line) < 200:
                sections.required.append(item)
        elif current == "nice":
            if bullet or len(line) < 200:
                sections.nice.append(item)
        elif current == "apply":
            sections.apply.append(line)
    return sections


def _clean_title(text: str) -> str:
    text = _GENDER_RE.sub("", text).strip(" -–—:")
    return re.sub(r"\s+", " ", text)


def _clean_company(text: str) -> str:
    return _PAREN_RE.sub("", text).strip(" -–—:,")


def _first_lines(lines: list[str], n: int = 4) -> list[str]:
    return [line for line in lines if line][:n]


def _extract_header(lines: list[str], parsed: ParsedPosting) -> None:
    for line in lines:
        for key, rx in _FIELD_RE.items():
            m = rx.match(line)
            if m and not getattr(parsed, key):
                value = m.group(1).strip()
                if key == "title":
                    value = _clean_title(value)
                elif key == "company":
                    value = _clean_company(value)
                setattr(parsed, key, value)
    head = _first_lines(lines)
    if not parsed.title and head:
        first = head[0]
        if len(first) <= 90 and _classify_heading(first) is None and ":" not in first:
            parts = _SEPARATOR_RE.split(first)
            parsed.title = _clean_title(parts[0])
            if len(parts) > 1 and not parsed.company:
                parsed.company = _clean_company(parts[1])
    if len(head) > 1 and (not parsed.company or not parsed.location):
        second = head[1]
        if ":" not in second and len(second) <= 90 and _classify_heading(second) is None:
            parts = _SEPARATOR_RE.split(second)
            if len(parts) >= 2:
                parsed.company = parsed.company or _clean_company(parts[0])
                parsed.location = parsed.location or parts[-1].strip()
    if not parsed.company:
        for line in lines:
            m = re.match(r"^about\s+(?!us\b|you\b|the\b)([A-Z][\w&.\- ]{1,50})$", line, re.I)
            if m:
                parsed.company = _clean_company(m.group(1))
                break
    if not parsed.location:
        for line in lines[:15]:
            m = _REMOTE_RE.search(line)
            if m:
                parsed.location = m.group(0).strip(" .,")
                break


def _split_inline_nice(required: list[str], nice: list[str]) -> tuple[list[str], list[str]]:
    req_out: list[str] = []
    nice_out = list(nice)
    for item in required:
        if _INLINE_NICE_RE.search(item):
            nice_out.append(item)
        else:
            req_out.append(item)
    return req_out, nice_out


def _instructions(lines: list[str], apply_section: list[str]) -> str | None:
    if apply_section:
        return " ".join(apply_section).strip() or None
    hits = [line for line in lines if _INSTRUCTION_HINT_RE.search(line) and len(line) < 400]
    return " ".join(hits[-3:]) or None


def detect_no_cover_letter(text: str) -> bool:
    return bool(NO_COVER_LETTER_RE.search(text))


def heuristic_parse(text: str, vocabulary: TechVocabulary | None = None) -> ParsedPosting:
    vocab = vocabulary or default_vocabulary()
    lines = [line.strip() for line in text.split("\n")]
    parsed = ParsedPosting(method="heuristic")
    _extract_header(lines, parsed)
    sections = _split_sections(lines)
    parsed.requirements, parsed.nice_to_haves = _split_inline_nice(sections.required, sections.nice)
    parsed.application_instructions = _instructions(lines, sections.apply)
    parsed.no_cover_letter = detect_no_cover_letter(text)
    parsed.tech_stack = sorted(vocab.find(text), key=str.lower)
    if not parsed.requirements:
        parsed.warnings.append(
            "No requirements section was recognised. Add the key requirements manually."
        )
    return parsed
