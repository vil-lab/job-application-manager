"""Turn a profile into atomic, ID-labelled facts. Only facts in a pack reach a model.

Contact details (email, phone, links) are never turned into facts: the letter header and
signature are added locally after generation.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from jobapp.domain.schemas import AchievementDoc, ProfileDoc
from jobapp.domain.text import TechVocabulary, default_vocabulary, keywords

FactKind = Literal[
    "summary", "experience", "achievement", "project", "skill", "education", "language"
]

_NUMBER_RE = re.compile(
    r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:[.,]\d+)?)(?:\s*(%|percent|per cent|x\b|k\b|m\b))?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Fact:
    id: str
    kind: FactKind
    text: str
    raw: str
    tech: frozenset[str]
    keywords: frozenset[str]
    tags: tuple[str, ...] = ()
    parent_id: str | None = None
    org: str | None = None
    end_month: str | None = None
    is_current: bool = False

    def render(self) -> str:
        suffix = f" | tags: {', '.join(self.tags)}" if self.tags else ""
        return f"{self.id} | {self.text}{suffix}"


def parse_number(token: str) -> float | None:
    cleaned = token.strip()
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", cleaned):
        cleaned = cleaned.replace(",", "")
    cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def numbers_in(text: str) -> set[float]:
    found: set[float] = set()
    for m in _NUMBER_RE.finditer(text):
        value = parse_number(m.group(1))
        if value is not None:
            found.add(value)
    return found


def _span(start: str | None, end: str | None) -> str:
    if not start and not end:
        return ""
    return f"{start or '?'} – {end or 'present'}"


def _months_between(start: str, end: str | None, today: date) -> int:
    sy, sm = (int(x) for x in [*start.split("-"), "1"][:2])
    if end:
        ey, em = (int(x) for x in [*end.split("-"), "12"][:2])
    else:
        ey, em = today.year, today.month
    return max(0, (ey - sy) * 12 + (em - sm) + 1)


def total_experience_years(doc: ProfileDoc, today: date | None = None) -> int:
    """Whole years covered by the work history (overlaps merged by month)."""
    today = today or date.today()
    months: set[tuple[int, int]] = set()
    for exp in doc.experience:
        if not exp.start:
            continue
        sy, sm = (int(x) for x in [*exp.start.split("-"), "1"][:2])
        count = _months_between(exp.start, exp.end, today)
        for i in range(count):
            y, m = divmod(sm - 1 + i, 12)
            months.add((sy + y, m + 1))
    return len(months) // 12


@dataclass
class FactPack:
    facts: list[Fact]
    vocabulary: TechVocabulary
    total_years: int = 0
    skill_years: dict[str, float] = field(default_factory=dict)
    by_id: dict[str, Fact] = field(init=False)

    def __post_init__(self) -> None:
        self.by_id = {f.id: f for f in self.facts}

    @property
    def ids(self) -> list[str]:
        return [f.id for f in self.facts]

    def render(self) -> str:
        return "\n".join(f.render() for f in self.facts)

    def subset(self, ids: Iterable[str]) -> FactPack:
        wanted = set(ids)
        ordered = [f for f in self.facts if f.id in wanted]
        return FactPack(ordered, self.vocabulary, self.total_years, dict(self.skill_years))

    def tech_terms(self, ids: Iterable[str] | None = None) -> set[str]:
        facts = self.facts if ids is None else [self.by_id[i] for i in ids if i in self.by_id]
        out: set[str] = set()
        for f in facts:
            out |= f.tech
        return out

    def numbers(self, ids: Iterable[str] | None = None) -> set[float]:
        facts = self.facts if ids is None else [self.by_id[i] for i in ids if i in self.by_id]
        out: set[float] = set()
        for f in facts:
            out |= numbers_in(f.text)
        return out

    def all_text(self) -> str:
        return "\n".join(f.text for f in self.facts)


def profile_vocabulary(doc: ProfileDoc) -> TechVocabulary:
    return default_vocabulary().with_extra((s.name, s.aliases) for s in doc.skills)


def _achievement_fact(
    fid: str,
    a: AchievementDoc,
    vocab: TechVocabulary,
    *,
    context: str,
    parent_id: str | None,
    org: str | None,
    end: str | None,
    current: bool,
) -> Fact:
    text = f"[{context}] {a.text}" if context else a.text
    if a.metric and a.metric not in a.text:
        text += f" (metric: {a.metric})"
    return Fact(
        id=fid,
        kind="achievement",
        text=text,
        raw=a.text,
        tech=frozenset(
            vocab.find(a.text) | {t for tag in a.tags for t in vocab.find(tag.replace("-", " "))}
        ),
        keywords=frozenset(keywords(a.text) | {k for t in a.tags for k in keywords(t)}),
        tags=tuple(a.tags),
        parent_id=parent_id,
        org=org,
        end_month=end,
        is_current=current,
    )


def build_facts(doc: ProfileDoc, today: date | None = None) -> FactPack:
    """All facts of a profile with stable IDs (E1.., A1.., P1.., S1.., D1.., L1.., M1)."""
    vocab = profile_vocabulary(doc)
    facts: list[Fact] = []
    if doc.summary:
        facts.append(
            Fact(
                "M1",
                "summary",
                f"Summary: {doc.summary}",
                doc.summary,
                frozenset(vocab.find(doc.summary)),
                frozenset(keywords(doc.summary)),
            )
        )
    a_counter = 0
    for i, exp in enumerate(doc.experience, start=1):
        eid = f"E{i}"
        span = _span(exp.start, exp.end)
        where = f" ({exp.location})" if exp.location else ""
        desc = f" {exp.description}" if exp.description else ""
        text = f"{exp.role} at {exp.company}{where}, {span}.{desc}"
        facts.append(
            Fact(
                eid,
                "experience",
                text,
                f"{exp.role} at {exp.company}",
                frozenset(vocab.find(text)),
                frozenset(keywords(f"{exp.role} {exp.description or ''}")),
                org=exp.company,
                end_month=exp.end,
                is_current=exp.end is None,
            )
        )
        for a in exp.achievements:
            if not a.active:
                continue
            a_counter += 1
            facts.append(
                _achievement_fact(
                    f"A{a_counter}",
                    a,
                    vocab,
                    context=f"{eid}: {exp.role} at {exp.company}, {span}",
                    parent_id=eid,
                    org=exp.company,
                    end=exp.end,
                    current=exp.end is None,
                )
            )
    for i, proj in enumerate(doc.projects, start=1):
        pid = f"P{i}"
        span = _span(proj.start, proj.end)
        span_txt = f" ({span})" if span else ""
        desc = f": {proj.description}" if proj.description else ""
        text = f"Project {proj.name}{span_txt}{desc}"
        facts.append(
            Fact(
                pid,
                "project",
                text,
                proj.name,
                frozenset(vocab.find(text)),
                frozenset(keywords(f"{proj.name} {proj.description or ''}")),
                org=proj.name,
                end_month=proj.end,
                is_current=proj.end is None,
            )
        )
        for a in proj.achievements:
            if not a.active:
                continue
            a_counter += 1
            facts.append(
                _achievement_fact(
                    f"A{a_counter}",
                    a,
                    vocab,
                    context=f"{pid}: project {proj.name}",
                    parent_id=pid,
                    org=proj.name,
                    end=proj.end,
                    current=proj.end is None,
                )
            )
    for a in doc.achievements:
        if not a.active:
            continue
        a_counter += 1
        facts.append(
            _achievement_fact(
                f"A{a_counter}",
                a,
                vocab,
                context="",
                parent_id=None,
                org=None,
                end=None,
                current=False,
            )
        )
    skill_years: dict[str, float] = {}
    for i, s in enumerate(doc.skills, start=1):
        details = ", ".join(
            x
            for x in (
                s.category,
                s.level,
                f"{s.years:g} years" if s.years is not None else None,
            )
            if x
        )
        text = f"Skill: {s.name}" + (f" ({details})" if details else "")
        tech = vocab.find(s.name) or {s.name}
        if s.years is not None:
            for t in tech:
                skill_years[t] = s.years
        facts.append(
            Fact(
                f"S{i}",
                "skill",
                text,
                s.name,
                frozenset(tech),
                frozenset(keywords(" ".join([s.name, *s.aliases]))),
            )
        )
    for i, ed in enumerate(doc.education, start=1):
        what = " ".join(x for x in (ed.degree, ed.field) if x) or "Studies"
        span = _span(ed.start, ed.end)
        text = f"Education: {what}, {ed.institution}" + (f", {span}" if span else "")
        if ed.notes:
            text += f". {ed.notes}"
        facts.append(
            Fact(
                f"D{i}",
                "education",
                text,
                what,
                frozenset(vocab.find(text)),
                frozenset(keywords(f"{what} {ed.notes or ''}")),
                org=ed.institution,
                end_month=ed.end,
            )
        )
    for i, lang in enumerate(doc.languages, start=1):
        level = f" ({lang.proficiency})" if lang.proficiency else ""
        text = f"Language: {lang.language}{level}"
        facts.append(
            Fact(
                f"L{i}",
                "language",
                text,
                lang.language,
                frozenset(),
                frozenset(keywords(lang.language)),
            )
        )
    return FactPack(facts, vocab, total_experience_years(doc, today), skill_years)
