"""Deterministic relevance scoring of facts against posting requirements (no LLM)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from jobapp.domain.schemas import Coverage, Mode, Requirement
from jobapp.domain.text import keywords
from jobapp.generation.fact_pack import Fact, FactPack

TECH_WEIGHT = 3.0
TAG_WEIGHT = 2.0
KEYWORD_WEIGHT = 1.0
RECENCY_BONUS = 0.3

_YEARS_RE = re.compile(r"(\d{1,2})\s*\+?\s*(?:\+\s*)?years?", re.IGNORECASE)
_ALTERNATIVE_RE = re.compile(r"\bor\b|\boder\b|\s/\s", re.IGNORECASE)

ACHIEVEMENT_LIMITS = {
    (Mode.LETTER, "standard"): 6,
    (Mode.LETTER, "short"): 4,
    (Mode.MESSAGE, "standard"): 3,
    (Mode.MESSAGE, "short"): 2,
}


@dataclass
class RequirementMatch:
    requirement: Requirement
    tech: set[str]
    scores: list[tuple[str, float]] = field(default_factory=list)
    coverage: Coverage = Coverage.NOT_COVERED
    missing_tech: set[str] = field(default_factory=set)
    note: str | None = None

    @property
    def evidence(self) -> list[str]:
        return [fid for fid, score in self.scores[:3] if score > 0]


@dataclass
class Selection:
    pack: FactPack
    matches: list[RequirementMatch]
    achievement_ids: list[str]

    def match_for(self, req_id: str) -> RequirementMatch | None:
        return next((m for m in self.matches if m.requirement.req_id == req_id), None)


def score_fact(req_keywords: set[str], req_tech: set[str], fact: Fact) -> float:
    tech = len(req_tech & fact.tech) * TECH_WEIGHT
    tag_kw = {k for t in fact.tags for k in keywords(t.replace("-", " "))}
    tags = len(req_keywords & tag_kw) * TAG_WEIGHT
    words = len(req_keywords & set(fact.keywords)) * KEYWORD_WEIGHT
    return tech + tags + words


def _recent(fact: Fact, today: date) -> bool:
    if fact.is_current:
        return True
    if not fact.end_month:
        return False
    return int(fact.end_month[:4]) >= today.year - 3


def _coverage(
    req: Requirement, req_tech: set[str], req_kw: set[str], full: FactPack, best: float
) -> tuple[Coverage, set[str], str | None]:
    profile_tech = full.tech_terms()
    note: str | None = None
    if req_tech:
        have = req_tech & profile_tech
        missing = req_tech - profile_tech
        alternatives = bool(_ALTERNATIVE_RE.search(req.text))
        if not have:
            return (
                Coverage.NOT_COVERED,
                missing,
                f"Not in your profile: {', '.join(sorted(missing))}",
            )
        if missing and not alternatives:
            note = f"Not in your profile: {', '.join(sorted(missing))}"
            return Coverage.PARTIAL, missing, note
        coverage = Coverage.MET
        years = _YEARS_RE.search(req.text)
        if years:
            needed = int(years.group(1))
            known = [full.skill_years[t] for t in have if t in full.skill_years]
            available = max(known) if known else float(full.total_years)
            if available < needed:
                coverage = Coverage.PARTIAL
                note = f"Asks for {needed}+ years; your profile shows about {available:g}."
        return coverage, set() if alternatives else missing, note
    if not req_kw:
        return Coverage.NOT_COVERED, set(), None
    if best >= max(2.0, len(req_kw) * 0.5):
        return Coverage.MET, set(), None
    if best >= 1.0:
        return Coverage.PARTIAL, set(), "Only a loose keyword match; check this one."
    return Coverage.NOT_COVERED, set(), None


def select(
    full: FactPack,
    requirements: list[Requirement],
    *,
    mode: Mode = Mode.LETTER,
    length: str = "standard",
    posting_text: str = "",
    today: date | None = None,
) -> Selection:
    """Score all facts, pick the most relevant ones and build the evidence map."""
    today = today or date.today()
    vocab = full.vocabulary
    matches: list[RequirementMatch] = []
    totals: dict[str, float] = {f.id: 0.0 for f in full.facts}
    for req in requirements:
        req_tech = vocab.find(req.text)
        req_kw = keywords(req.text)
        weight = 1.0 if req.kind == "required" else 0.5
        scored = []
        for fact in full.facts:
            s = score_fact(req_kw, req_tech, fact)
            if s > 0:
                scored.append((fact.id, s))
                totals[fact.id] += s * weight
        scored.sort(key=lambda x: (-x[1], x[0]))
        best = scored[0][1] if scored else 0.0
        coverage, missing, note = _coverage(req, req_tech, req_kw, full, best)
        matches.append(RequirementMatch(req, req_tech, scored, coverage, missing, note))

    posting_tech = vocab.find(posting_text)
    posting_kw = keywords(posting_text)
    for fact in full.facts:
        totals[fact.id] += 0.5 * score_fact(posting_kw, posting_tech, fact) / 3
        if _recent(fact, today):
            totals[fact.id] += RECENCY_BONUS

    achievements = [f for f in full.facts if f.kind == "achievement"]
    limit = ACHIEVEMENT_LIMITS.get((mode, length), 6)
    ranked = sorted(achievements, key=lambda f: (-totals[f.id], f.id))
    chosen = [f.id for f in ranked[:limit]]

    selected: list[str] = []
    for fact in full.facts:
        if (
            fact.kind in {"summary", "education", "language"}
            or fact.kind == "experience"
            or (fact.kind == "achievement" and fact.id in chosen)
        ):
            selected.append(fact.id)
    projects = sorted(
        (f for f in full.facts if f.kind == "project"), key=lambda f: (-totals[f.id], f.id)
    )
    parent_ids = {full.by_id[a].parent_id for a in chosen}
    selected += [p.id for p in projects[:3] if totals[p.id] > RECENCY_BONUS or p.id in parent_ids]
    skills = sorted(
        (f for f in full.facts if f.kind == "skill"), key=lambda f: (-totals[f.id], f.id)
    )
    selected += [s.id for s in skills[:15]]
    for m in matches:
        selected += m.evidence
    pack = full.subset(selected)
    for m in matches:
        m.scores = [(fid, s) for fid, s in m.scores if fid in pack.by_id]
    return Selection(pack=pack, matches=matches, achievement_ids=chosen)
