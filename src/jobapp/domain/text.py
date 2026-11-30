"""Text utilities: tech vocabulary and keyword extraction (pure; reads only the bundled list)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

STOPWORDS: frozenset[str] = frozenset(
    [
        "a",
        "about",
        "above",
        "after",
        "again",
        "against",
        "all",
        "also",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "because",
        "been",
        "before",
        "being",
        "below",
        "between",
        "both",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "down",
        "during",
        "each",
        "either",
        "etc",
        "few",
        "for",
        "from",
        "further",
        "get",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "itself",
        "just",
        "let",
        "like",
        "many",
        "may",
        "me",
        "more",
        "most",
        "must",
        "my",
        "no",
        "nor",
        "not",
        "now",
        "of",
        "off",
        "on",
        "once",
        "only",
        "or",
        "other",
        "our",
        "ours",
        "out",
        "over",
        "own",
        "per",
        "plus",
        "same",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "us",
        "very",
        "via",
        "was",
        "we",
        "well",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "within",
        "without",
        "would",
        "you",
        "your",
        "yours",
        "ability",
        "able",
        "across",
        "ideally",
        "additional",
        "advantage",
        "apply",
        "applicants",
        "area",
        "based",
        "best",
        "bring",
        "candidate",
        "candidates",
        "closely",
        "company",
        "daily",
        "degree",
        "demonstrated",
        "desired",
        "role",
        "environment",
        "equivalent",
        "excellent",
        "expected",
        "experience",
        "experienced",
        "expertise",
        "familiar",
        "familiarity",
        "great",
        "good",
        "hands-on",
        "including",
        "join",
        "knowledge",
        "least",
        "looking",
        "minimum",
        "new",
        "opportunity",
        "position",
        "preferred",
        "proficiency",
        "proficient",
        "proven",
        "related",
        "relevant",
        "required",
        "requirement",
        "requirements",
        "responsibilities",
        "responsible",
        "skill",
        "skills",
        "solid",
        "strong",
        "team",
        "teams",
        "understanding",
        "using",
        "use",
        "work",
        "working",
        "year",
        "years",
        "plus",
        "bonus",
        "nice",
        "have",
        "has",
        "want",
        "we'll",
        "you'll",
        "you're",
        "we're",
        "things",
        "thing",
        "lot",
        "lots",
        "highly",
        "passion",
        "passionate",
        "love",
        "etc",
        "e.g",
        "i.e",
        "eg",
        "ie",
        "someone",
        "something",
    ]
)

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#.\-]*[A-Za-z0-9+#]|[A-Za-z]")


def stem(word: str) -> str:
    w = word.lower()
    for suffix in ("ies",):
        if w.endswith(suffix) and len(w) > 5:
            return w[: -len(suffix)] + "y"
    if w.endswith("ing") and len(w) > 6:
        return w[:-3]
    if w.endswith("ed") and len(w) > 5:
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 4:
        return w[:-1]
    return w


def keywords(text: str) -> set[str]:
    """Lower-cased, lightly stemmed content words without stopwords."""
    out: set[str] = set()
    for match in _WORD_RE.finditer(text):
        word = match.group(0).strip(".-").lower()
        if len(word) < 2 or word in STOPWORDS:
            continue
        out.add(stem(word))
    return out


@dataclass(frozen=True)
class TechTerm:
    canonical: str
    variants: tuple[str, ...]
    case_sensitive: bool = False


_BOUNDARY_BEFORE = r"(?<![\w+#./\-])"
_BOUNDARY_AFTER = r"(?![\w+#]|\.\w|-\w)"


class TechVocabulary:
    """Finds technology names in text and maps aliases to canonical names."""

    def __init__(self, terms: Iterable[TechTerm]) -> None:
        self.terms: tuple[TechTerm, ...] = tuple(terms)
        self._lookup_ci: dict[str, str] = {}
        self._lookup_cs: dict[str, str] = {}
        ci_variants: list[str] = []
        cs_variants: list[str] = []
        for term in self.terms:
            for variant in (term.canonical, *term.variants):
                if term.case_sensitive:
                    self._lookup_cs[variant] = term.canonical
                    cs_variants.append(variant)
                else:
                    self._lookup_ci[variant.lower()] = term.canonical
                    ci_variants.append(variant)
        self._ci_re = self._compile(ci_variants, re.IGNORECASE)
        self._cs_re = self._compile(cs_variants, 0)

    @staticmethod
    def _compile(variants: list[str], flags: int) -> re.Pattern[str] | None:
        if not variants:
            return None
        ordered = sorted(set(variants), key=len, reverse=True)
        alternation = "|".join(re.escape(v) for v in ordered)
        return re.compile(f"{_BOUNDARY_BEFORE}(?:{alternation}){_BOUNDARY_AFTER}", flags)

    def find(self, text: str) -> set[str]:
        """Canonical names of all technologies mentioned in ``text``."""
        return {canonical for canonical, _start, _end in self.find_spans(text)}

    def find_spans(self, text: str) -> list[tuple[str, int, int]]:
        spans: list[tuple[str, int, int]] = []
        if self._ci_re is not None:
            for m in self._ci_re.finditer(text):
                spans.append((self._lookup_ci[m.group(0).lower()], m.start(), m.end()))
        if self._cs_re is not None:
            for m in self._cs_re.finditer(text):
                spans.append((self._lookup_cs[m.group(0)], m.start(), m.end()))
        return sorted(spans, key=lambda s: s[1])

    def canonical(self, name: str) -> str | None:
        found = self.find(name)
        if len(found) == 1:
            return next(iter(found))
        return self._lookup_ci.get(name.lower()) or self._lookup_cs.get(name)

    def with_extra(self, extra: Iterable[tuple[str, Iterable[str]]]) -> TechVocabulary:
        """Add (canonical, aliases) pairs, e.g. profile skills; existing terms win."""
        added: list[TechTerm] = []
        known = {t.canonical.lower() for t in self.terms}
        for canonical, aliases in extra:
            canonical = canonical.strip()
            if not canonical:
                continue
            existing = self.canonical(canonical)
            if existing is not None or canonical.lower() in known:
                aliases = [a for a in aliases if self.canonical(a) is None]
                if aliases and existing:
                    added.append(TechTerm(existing, tuple(aliases)))
                continue
            known.add(canonical.lower())
            added.append(TechTerm(canonical, tuple(a for a in aliases if a.strip())))
        if not added:
            return self
        return TechVocabulary((*self.terms, *added))


def parse_terms(text: str) -> list[TechTerm]:
    terms: list[TechTerm] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        case_sensitive = line.startswith("!")
        parts = [p.strip() for p in line.lstrip("!").split("|") if p.strip()]
        terms.append(TechTerm(parts[0], tuple(parts[1:]), case_sensitive))
    return terms


@lru_cache(maxsize=1)
def default_vocabulary() -> TechVocabulary:
    text = resources.files("jobapp.resources").joinpath("tech_terms.txt").read_text("utf-8")
    return TechVocabulary(parse_terms(text))
