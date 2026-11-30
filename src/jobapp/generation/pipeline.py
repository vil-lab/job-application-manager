"""Letter generation pipeline: select -> (analyze -> write -> validate -> retry) -> assemble."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from jinja2 import Environment, PackageLoader, StrictUndefined
from pydantic import ValidationError

from jobapp.domain.schemas import (
    GapHandling,
    GapItem,
    GenerationOptions,
    Length,
    Mode,
    Paragraph,
    ProfileDoc,
    Requirement,
    Tone,
)
from jobapp.generation.fact_pack import FactPack, build_facts
from jobapp.generation.gap_report import deterministic_gap_items, merge_analysis
from jobapp.generation.selection import Selection, select
from jobapp.generation.template_mode import build_template_letter
from jobapp.generation.validator import GroundingValidator, ValidationReport
from jobapp.llm.base import LLMProvider, LLMResponseError

PROMPT_VERSION = "v1"
LANGUAGE_NAMES = {"en": "English"}
MESSAGE_MAX_CHARS = 700

_env = Environment(
    loader=PackageLoader("jobapp.generation", "prompts"),
    undefined=StrictUndefined,
    autoescape=False,
    keep_trailing_newline=True,
)

ANALYZE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "req_id": {"type": "string"},
                    "coverage": {"type": "string", "enum": ["met", "partial", "not_covered"]},
                    "fact_ids": {"type": "array", "items": {"type": "string"}},
                    "rationale": {"type": "string"},
                },
                "required": ["req_id", "coverage", "fact_ids", "rationale"],
            },
        }
    },
    "required": ["requirements"],
}

WRITE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "paragraphs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sentences": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string"},
                                "kind": {
                                    "type": "string",
                                    "enum": ["claim", "generic", "gap", "placeholder"],
                                },
                                "fact_ids": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["text", "kind", "fact_ids"],
                        },
                    }
                },
                "required": ["sentences"],
            },
        }
    },
    "required": ["paragraphs"],
}

LENGTH_INSTRUCTIONS = {
    (Mode.LETTER, Length.SHORT): "about 150-200 words in 3 short paragraphs",
    (Mode.LETTER, Length.STANDARD): "about 280-380 words in 4 paragraphs",
    (Mode.MESSAGE, Length.SHORT): "at most 400 characters in one paragraph",
    (Mode.MESSAGE, Length.STANDARD): "at most 650 characters in one paragraph",
}
GAP_INSTRUCTIONS = {
    GapHandling.HONEST_SENTENCE: (
        "for the most important not_covered requirements (at most 2) write one honest 'gap' "
        "sentence that acknowledges the gap without claiming it. Never pretend."
    ),
    GapHandling.PLACEHOLDER: (
        "for the most important not_covered requirements (at most 2) add a 'placeholder' "
        "sentence exactly like: [[ADD: your experience with <topic> — or delete this sentence]]"
    ),
    GapHandling.OMIT: "do not mention not_covered requirements at all.",
}
CLOSING_WORDS = {
    Tone.PROFESSIONAL: "Kind regards",
    Tone.WARM: "Warm regards",
    Tone.ENTHUSIASTIC: "Best regards",
    Tone.CONCISE: "Regards",
}
_FRAME_SENTENCE_RE = re.compile(
    r"^(dear\b|to whom it may concern|(kind|best|warm) regards|regards,|sincerely|yours (sincerely|"
    r"faithfully|truly))",
    re.IGNORECASE,
)


@dataclass
class JobContext:
    title: str | None
    company: str | None
    posting_text: str
    requirements: list[Requirement]
    tech_stack: list[str] = field(default_factory=list)
    contact_person: str | None = None


@dataclass
class GenerationResult:
    body_text: str
    paragraphs: list[Paragraph]
    gap_items: list[GapItem]
    report: ValidationReport
    origin: Literal["generated", "template"]
    provider: str | None
    model: str | None
    is_cloud: bool
    prompt_version: str
    fact_ids_used: list[str]
    attempts: int = 1
    notes: list[str] = field(default_factory=list)


def fence_untrusted(text: str) -> str:
    return re.sub(r"</?\s*job_posting\s*>", "[removed tag]", text, flags=re.IGNORECASE)


def make_validator(pack: FactPack, doc: ProfileDoc, job: JobContext) -> GroundingValidator:
    names = [job.company, job.title, job.contact_person, doc.contact.full_name]
    if doc.preferences.signature:
        names.append(doc.preferences.signature)
    return GroundingValidator(
        pack,
        posting_text=job.posting_text,
        allowed_names=[n for n in names if n],
        posting_tech=job.tech_stack,
    )


def _render_system(options: GenerationOptions) -> str:
    language = LANGUAGE_NAMES.get(options.language, options.language)
    return _env.get_template("system_v1.j2").render(language_name=language)


def _analyze(
    provider: LLMProvider, selection: Selection, job: JobContext, system: str
) -> list[GapItem]:
    if not job.requirements:
        return []
    user = _env.get_template("analyze_user_v1.j2").render(
        facts=selection.pack.render(),
        requirements=job.requirements,
        posting=fence_untrusted(job.posting_text),
    )
    raw = provider.generate_json(system=system, user=user, schema=ANALYZE_SCHEMA, max_tokens=2000)
    items = raw.get("requirements")
    if not isinstance(items, list):
        raise LLMResponseError("The analysis did not contain a requirements list.")
    return merge_analysis(selection, [i for i in items if isinstance(i, dict)])


def _parse_paragraphs(raw: dict[str, Any]) -> list[Paragraph]:
    try:
        paragraphs = [Paragraph.model_validate(p) for p in raw.get("paragraphs", [])]
    except ValidationError as exc:
        raise LLMResponseError(f"The letter did not match the schema: {exc}") from exc
    cleaned: list[Paragraph] = []
    for p in paragraphs:
        sentences = [
            s
            for s in p.sentences
            if s.text.strip() and not _FRAME_SENTENCE_RE.match(s.text.strip())
        ]
        if sentences:
            cleaned.append(Paragraph(sentences=sentences))
    if not cleaned:
        raise LLMResponseError("The model returned an empty letter.")
    return cleaned


def _write(
    provider: LLMProvider,
    selection: Selection,
    gaps: list[GapItem],
    job: JobContext,
    options: GenerationOptions,
    system: str,
    feedback: str | None,
) -> list[Paragraph]:
    user = _env.get_template("write_user_v1.j2").render(
        facts=selection.pack.render(),
        title=job.title,
        company=job.company,
        gaps=gaps,
        posting=fence_untrusted(job.posting_text),
        mode=options.mode.value,
        tone=options.tone.value,
        length_instruction=LENGTH_INSTRUCTIONS[(options.mode, options.length)],
        gap_instruction=GAP_INSTRUCTIONS[options.gap_handling],
        feedback=feedback,
    )
    raw = provider.generate_json(system=system, user=user, schema=WRITE_SCHEMA, max_tokens=2500)
    return _parse_paragraphs(raw)


def profile_links(doc: ProfileDoc) -> list[str]:
    """Website, LinkedIn and GitHub as short, readable URLs for the letter header."""
    c = doc.contact
    links = []
    for url in (c.website, c.linkedin, c.github):
        if url:
            short = re.sub(r"^(https?://)?(www\.)?", "", url.strip(), flags=re.IGNORECASE)
            links.append(short.rstrip("/"))
    return links


def assemble_letter(
    paragraphs: list[Paragraph],
    doc: ProfileDoc,
    job: JobContext,
    options: GenerationOptions,
    today: date | None = None,
) -> str:
    today = today or date.today()
    body = "\n\n".join(p.text for p in paragraphs if p.text)
    name = doc.preferences.signature or doc.contact.full_name
    closing = f"{CLOSING_WORDS[options.tone]},\n{name}"
    if options.mode == Mode.MESSAGE:
        return f"{body}\n\n{closing}"
    c = doc.contact
    contact_line = " · ".join(x for x in (c.location, c.email, c.phone) if x)
    if job.contact_person:
        salutation = f"Dear {job.contact_person},"
    elif job.company:
        salutation = f"Dear {job.company} hiring team,"
    else:
        salutation = "Dear Hiring Manager,"
    header = "\n".join(x for x in (c.full_name, contact_line, " · ".join(profile_links(doc))) if x)
    dated = f"{today.day} {today:%B %Y}"
    return f"{header}\n\n{dated}\n\n{salutation}\n\n{body}\n\n{closing}"


def _used_fact_ids(paragraphs: list[Paragraph]) -> list[str]:
    seen: dict[str, None] = {}
    for p in paragraphs:
        for s in p.sentences:
            for fid in s.fact_ids:
                seen.setdefault(fid, None)
    return list(seen)


def generate_letter(
    doc: ProfileDoc,
    job: JobContext,
    options: GenerationOptions,
    provider: LLMProvider | None = None,
    *,
    today: date | None = None,
) -> GenerationResult:
    full = build_facts(doc, today)
    selection = select(
        full,
        job.requirements,
        mode=options.mode,
        length=options.length.value,
        posting_text=job.posting_text,
        today=today,
    )
    validator = make_validator(selection.pack, doc, job)
    notes: list[str] = []
    attempts = 1

    if provider is None:
        gaps = deterministic_gap_items(selection)
        paragraphs = build_template_letter(
            selection, gaps, options, company=job.company, title=job.title
        )
        report = validator.validate_paragraphs(paragraphs)
        origin: Literal["generated", "template"] = "template"
    else:
        system = _render_system(options)
        gaps = _analyze(provider, selection, job, system)
        try:
            paragraphs = _write(provider, selection, gaps, job, options, system, None)
            report = validator.validate_paragraphs(paragraphs)
            feedback = report.as_feedback() if report.errors else None
        except LLMResponseError as exc:
            paragraphs, report = [], ValidationReport()
            feedback = f"- Invalid output: {exc}"
        if feedback:
            attempts = 2
            paragraphs = _write(provider, selection, gaps, job, options, system, feedback)
            report = validator.validate_paragraphs(paragraphs)
            notes.append("The first draft broke the grounding rules and was rewritten once.")
        origin = "generated"

    body = assemble_letter(paragraphs, doc, job, options, today)
    if options.mode == Mode.MESSAGE:
        body_only = "\n\n".join(p.text for p in paragraphs)
        if len(body_only) > MESSAGE_MAX_CHARS:
            notes.append(f"The message is {len(body_only)} characters; forms often allow less.")
    if report.errors:
        notes.append("Some sentences may not be supported by your profile. Review the highlights.")
    return GenerationResult(
        body_text=body,
        paragraphs=paragraphs,
        gap_items=gaps,
        report=report,
        origin=origin,
        provider=provider.name if provider else "template",
        model=provider.model if provider else None,
        is_cloud=bool(provider and not provider.is_local),
        prompt_version=PROMPT_VERSION if provider else "template_v1",
        fact_ids_used=_used_fact_ids(paragraphs),
        attempts=attempts,
        notes=notes,
    )


_DATE_LINE_RE = re.compile(r"^\d{1,2} [A-Z][a-z]+ \d{4}$")


def strip_letter_frame(text: str, doc: ProfileDoc) -> str:
    """Remove header, date, salutation and sign-off lines before validating edited text."""
    c = doc.contact
    identity = {x.strip().lower() for x in (c.full_name, doc.preferences.signature) if x}
    contact_bits = [x for x in (c.email, c.phone, c.location, *profile_links(doc)) if x]
    kept: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        low = stripped.lower().rstrip(",")
        if not stripped:
            kept.append("")
            continue
        if low in identity or _DATE_LINE_RE.match(stripped) or _FRAME_SENTENCE_RE.match(stripped):
            continue
        if any(bit in stripped for bit in contact_bits) and len(stripped) < 200:
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def validate_edited_text(
    doc: ProfileDoc, job: JobContext, text: str, today: date | None = None
) -> ValidationReport:
    """Check a user-edited letter against the whole profile (not just the selected facts)."""
    pack = build_facts(doc, today)
    return make_validator(pack, doc, job).validate_text(strip_letter_frame(text, doc))
