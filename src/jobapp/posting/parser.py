"""Posting parsing orchestrator: normalize -> LLM (optional) -> heuristic fallback."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from jobapp.domain.schemas import ParsedPosting
from jobapp.domain.text import default_vocabulary
from jobapp.llm.base import LLMError, LLMProvider
from jobapp.posting.heuristic import detect_no_cover_letter, heuristic_parse
from jobapp.posting.llm_extract import llm_extract
from jobapp.posting.normalize import NormalizedPosting, normalize_posting

log = logging.getLogger(__name__)


@dataclass
class ParseResult:
    parsed: ParsedPosting
    normalized: NormalizedPosting


def parse_posting(raw: str, provider: LLMProvider | None = None) -> ParseResult:
    normalized = normalize_posting(raw)
    heuristic = heuristic_parse(normalized.text)
    vocab = default_vocabulary()
    parsed = heuristic
    if provider is not None:
        try:
            llm = llm_extract(normalized.text, provider)
            parsed = llm.model_copy(
                update={
                    "title": llm.title or heuristic.title,
                    "company": llm.company or heuristic.company,
                    "location": llm.location or heuristic.location,
                    "requirements": llm.requirements or heuristic.requirements,
                    "nice_to_haves": llm.nice_to_haves or heuristic.nice_to_haves,
                    "application_instructions": llm.application_instructions
                    or heuristic.application_instructions,
                    "no_cover_letter": llm.no_cover_letter or heuristic.no_cover_letter,
                }
            )
            known = {vocab.canonical(t) or t for t in llm.tech_stack}
            parsed.tech_stack = sorted(known | set(heuristic.tech_stack), key=str.lower)
        except LLMError as exc:
            log.warning("LLM extraction failed: %s", exc)
            parsed = heuristic.model_copy(deep=True)
            parsed.warnings.insert(
                0, f"AI extraction failed ({exc}). Used the offline parser instead."
            )
    parsed.no_cover_letter = parsed.no_cover_letter or detect_no_cover_letter(normalized.text)
    parsed.language = normalized.language
    parsed.warnings = [*normalized.warnings, *parsed.warnings]
    if parsed.method == "heuristic" and normalized.language not in (None, "en"):
        parsed.warnings.append("The offline parser works best on English postings.")
    return ParseResult(parsed=parsed, normalized=normalized)
