"""Deterministic grounding checks: the enforcement point of the "no invented facts" rule.

The validator is heuristic by nature (paraphrases can slip through), so the UI also shows
which facts each sentence cites, and the user stays the final reviewer.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal

from jobapp.domain.schemas import Paragraph, Sentence, SentenceKind
from jobapp.generation.fact_pack import FactPack, numbers_in, parse_number

Severity = Literal["error", "warning"]

PLACEHOLDER_RE = re.compile(r"\[\[(.+?)\]\]", re.DOTALL)

_GAP_HINT_RE = re.compile(
    r"\bnot yet\b|\bhaven'?t\b|\bhave not\b|\bhas not\b|\bno (professional |direct |hands-on )?"
    r"experience\b|\blimited experience\b|\bnew to\b|\beager to learn\b|\bkeen to (learn|build)\b|"
    r"\bwould (like|love|be glad|be happy) to (learn|build|gain|develop)\b|\blooking forward to "
    r"learning\b|\bplan to\b|\bwhile i have not\b|\balthough i have not\b|\bnot worked\b|"
    r"\bnot used\b|\bstill learning\b|\bcurrently learning\b|\bfamiliari[sz]e\b",
    re.IGNORECASE,
)
_CLAIM_HINT_RE = re.compile(
    r"\bi am (an? |experienced|skilled|proficient|familiar|certified|fluent|an expert)|"
    r"\b(i|we)\s+(have|had|built|led|designed|developed|implemented|worked|used|managed|"
    r"created|delivered|migrated|introduced|automated|deployed|ran|maintained|wrote|shipped|"
    r"launched|scaled|cut|reduced|improved|increased|optimi[sz]ed|architected|owned|mentored|"
    r"operated|administered|configured|set up|trained|taught|gave|published|won)\b|"
    r"\bi'(ve|m)\b|\bmy (experience|background|work|expertise|skills?)\b|"
    r"\b(years|year) of experience\b|\bexperience (with|in)\b|\bexpert in\b|\bproficient in\b",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'“(\[A-Z0-9])")
_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
    "ninety": 90, "hundred": 100,
}  # fmt: skip
_NUMBER_WORD_RE = re.compile(
    r"\b(" + "|".join(_NUMBER_WORDS) + r")[\s-]+(percent|per cent|%|years?|months?|times|"
    r"engineers|developers|people|services|customers|clients|members|projects|teams|countries)\b",
    re.IGNORECASE,
)
_NUMERIC_RE = re.compile(
    r"(?<![\w.\-/])(\d{1,3}(?:,\d{3})+|\d+(?:[.,]\d+)?)(?![\w/])(\s*\+?\s*(%|percent|per cent|"
    r"x\b|k\b|m\b|million|billion|years?|months?))?",
    re.IGNORECASE,
)
_CAPWORD_RE = re.compile(r"\b[A-Z][A-Za-z0-9&'.\-]*[A-Za-z0-9]\b|\b[A-Z]\b")
COMMON_CAPITALIZED = frozenset(
    [
        "i",
        "dear",
        "hiring",
        "manager",
        "team",
        "sir",
        "madam",
        "regards",
        "sincerely",
        "best",
        "kind",
        "warm",
        "yours",
        "thank",
        "thanks",
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
        "english",
        "hello",
        "hi",
        "mr",
        "mrs",
        "ms",
        "dr",
    ]
)


@dataclass(frozen=True)
class Issue:
    code: str
    severity: Severity
    message: str
    sentence: str = ""


@dataclass
class ValidationReport:
    issues: list[Issue] = field(default_factory=list)
    placeholders: list[str] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def status(self) -> Literal["passed", "warnings", "failed"]:
        if self.errors:
            return "failed"
        if self.warnings:
            return "warnings"
        return "passed"

    def as_feedback(self) -> str:
        return "\n".join(f"- {i.message} (in: {i.sentence!r})" for i in self.errors)

    def to_json(self) -> list[dict[str, str]]:
        return [
            {"code": i.code, "severity": i.severity, "message": i.message, "sentence": i.sentence}
            for i in self.issues
        ]


def split_sentences(text: str) -> list[str]:
    out: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        block = " ".join(block.split())
        if block:
            out.extend(s.strip() for s in _SENTENCE_SPLIT_RE.split(block) if s.strip())
    return out


def is_gap_like(text: str) -> bool:
    return bool(_GAP_HINT_RE.search(text))


def is_claim_like(text: str) -> bool:
    return bool(_CLAIM_HINT_RE.search(text))


@dataclass(frozen=True)
class _NumberMention:
    value: float
    unit: str


def number_mentions(text: str) -> list[_NumberMention]:
    text = PLACEHOLDER_RE.sub(" ", text)
    found: list[_NumberMention] = []
    for m in _NUMERIC_RE.finditer(text):
        value = parse_number(m.group(1))
        if value is not None:
            found.append(_NumberMention(value, (m.group(3) or "").lower()))
    for m in _NUMBER_WORD_RE.finditer(text):
        found.append(_NumberMention(float(_NUMBER_WORDS[m.group(1).lower()]), m.group(2).lower()))
    return found


def _words(text: str) -> set[str]:
    return {w.lower().strip(".'") for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9&'.\-]*", text)}


class GroundingValidator:
    def __init__(
        self,
        pack: FactPack,
        *,
        posting_text: str = "",
        allowed_names: Iterable[str] = (),
        posting_tech: Iterable[str] = (),
    ) -> None:
        self.pack = pack
        self.vocab = pack.vocabulary
        self.pack_tech = pack.tech_terms()
        self.pack_numbers = pack.numbers()
        self.skill_years = set(pack.skill_years.values())
        self.posting_numbers = numbers_in(posting_text)
        self.posting_tech = set(posting_tech) | self.vocab.find(posting_text)
        names = [n.strip() for n in allowed_names if n and n.strip()]
        self.allowed_phrases = sorted(names, key=len, reverse=True)
        self.known_words = (
            _words(pack.all_text()) | _words(posting_text) | _words(" ".join(names))
        ) | COMMON_CAPITALIZED

    # ------------------------------------------------------------------ entry points

    def validate_paragraphs(self, paragraphs: list[Paragraph]) -> ValidationReport:
        report = ValidationReport()
        for p in paragraphs:
            for s in p.sentences:
                self._check(s, report, structured=True)
        return report

    def validate_text(self, text: str) -> ValidationReport:
        """Validate free text (e.g. after the user edited the letter)."""
        report = ValidationReport()
        for raw in split_sentences(text):
            kind = SentenceKind.GAP if is_gap_like(raw) else SentenceKind.GENERIC
            if PLACEHOLDER_RE.search(raw):
                kind = SentenceKind.PLACEHOLDER
            self._check(Sentence(text=raw, kind=kind), report, structured=False)
        return report

    # ------------------------------------------------------------------ checks

    def _check(self, s: Sentence, report: ValidationReport, *, structured: bool) -> None:
        text = s.text.strip()
        if not text:
            return
        for ph in PLACEHOLDER_RE.findall(text):
            report.placeholders.append(ph.strip())
        claim_like = s.kind == SentenceKind.CLAIM or (
            is_claim_like(text) and s.kind != SentenceKind.GAP and not is_gap_like(text)
        )
        if structured:
            self._check_citations(s, report)
        self._check_numbers(s, text, claim_like, report)
        without_names = self._strip_allowed(PLACEHOLDER_RE.sub(" ", text))
        self._check_tech(s, without_names, claim_like, report)
        self._check_names(text, self._strip_tech(without_names), claim_like, report)

    def _strip_allowed(self, text: str) -> str:
        """Remove the target company/title/contact so e.g. "Python" in a job title is no claim."""
        for phrase in self.allowed_phrases:
            text = re.sub(re.escape(phrase), " ", text, flags=re.IGNORECASE)
        return text

    def _strip_tech(self, text: str) -> str:
        spans = self.vocab.find_spans(text)
        for _name, start, end in sorted(spans, key=lambda x: x[1], reverse=True):
            text = text[:start] + " " * (end - start) + text[end:]
        return text

    def _check_citations(self, s: Sentence, report: ValidationReport) -> None:
        unknown = [fid for fid in s.fact_ids if fid not in self.pack.by_id]
        if unknown:
            report.issues.append(
                Issue(
                    "unknown_fact_id",
                    "error",
                    f"Cites fact IDs that do not exist: {', '.join(unknown)}",
                    s.text,
                )
            )
        if s.kind == SentenceKind.CLAIM and not [f for f in s.fact_ids if f in self.pack.by_id]:
            report.issues.append(
                Issue("uncited_claim", "error", "Claim sentence without a supporting fact.", s.text)
            )

    def _check_numbers(
        self, s: Sentence, text: str, claim_like: bool, report: ValidationReport
    ) -> None:
        cited = self.pack.numbers(s.fact_ids) if s.fact_ids else set()
        for mention in number_mentions(text):
            value = mention.value
            is_years = mention.unit.startswith("year")
            if is_years and (value <= self.pack.total_years or value in self.skill_years):
                continue
            if value in cited:
                continue
            if value in self.pack_numbers:
                if s.kind == SentenceKind.CLAIM and s.fact_ids:
                    report.issues.append(
                        Issue(
                            "number_not_in_cited_facts",
                            "warning",
                            f"The number {value:g} appears in your profile, but not in the facts "
                            "this sentence cites.",
                            text,
                        )
                    )
                continue
            if not claim_like and value in self.posting_numbers:
                continue
            report.issues.append(
                Issue(
                    "invented_number",
                    "error",
                    f"The number {value:g}{mention.unit and ' ' + mention.unit} is not in your "
                    "profile.",
                    text,
                )
            )

    def _check_tech(
        self, s: Sentence, clean: str, claim_like: bool, report: ValidationReport
    ) -> None:
        """``clean`` is the sentence without placeholders and allowed names."""
        if s.kind in (SentenceKind.GAP, SentenceKind.PLACEHOLDER) or is_gap_like(s.text):
            return
        text = s.text
        for tech in sorted(self.vocab.find(clean)):
            if tech in self.pack_tech:
                continue
            if claim_like:
                report.issues.append(
                    Issue(
                        "invented_skill",
                        "error",
                        f"Claims experience with {tech}, which is not in your profile.",
                        text,
                    )
                )
            elif tech not in self.posting_tech:
                report.issues.append(
                    Issue(
                        "unknown_tech",
                        "warning",
                        f"Mentions {tech}, which is neither in your profile nor in the posting.",
                        text,
                    )
                )

    def _check_names(
        self, text: str, clean: str, claim_like: bool, report: ValidationReport
    ) -> None:
        """``clean`` has placeholders, allowed names and tech terms blanked out."""
        unknown: list[str] = []
        for m in _CAPWORD_RE.finditer(clean):
            word = m.group(0)
            before = clean[: m.start()].rstrip()
            if not before or before.endswith((".", ":", '"', "“", "(", "!", "?")):
                continue  # sentence-initial capitalisation
            if word.lower().strip(".'") in self.known_words:
                continue
            unknown.append(word)
        if unknown:
            names = ", ".join(dict.fromkeys(unknown))
            report.issues.append(
                Issue(
                    "unknown_name",
                    "error" if claim_like else "warning",
                    f"Unknown name(s) not found in your profile or the posting: {names}",
                    text,
                )
            )
