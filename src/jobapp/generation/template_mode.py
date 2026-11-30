"""Non-AI letter builder. Grounded by construction: claims quote profile facts verbatim."""

from __future__ import annotations

import re

from jobapp.domain.schemas import (
    Coverage,
    GapHandling,
    GapItem,
    GenerationOptions,
    Length,
    Mode,
    Paragraph,
    Sentence,
    SentenceKind,
    Tone,
)
from jobapp.generation.fact_pack import Fact, FactPack
from jobapp.generation.selection import Selection

C = SentenceKind.CLAIM
G = SentenceKind.GENERIC

_IRREGULAR_PAST = frozenset(
    [
        "built",
        "led",
        "cut",
        "ran",
        "wrote",
        "gave",
        "made",
        "won",
        "grew",
        "drove",
        "took",
        "set",
        "brought",
        "taught",
        "became",
        "began",
        "kept",
        "sold",
        "spoke",
        "found",
        "held",
        "chose",
        "rebuilt",
        "shipped",
        "split",
        "sped",
    ]
)

_OPENINGS = {
    Tone.PROFESSIONAL: "I am writing to apply for {role} at {company}.",
    Tone.WARM: "I was glad to come across {role} at {company} and would like to apply.",
    Tone.ENTHUSIASTIC: "I am excited to apply for {role} at {company}.",
    Tone.CONCISE: "Please accept my application for {role} at {company}.",
}
_CLOSINGS = {
    Tone.PROFESSIONAL: [
        "I would welcome the opportunity to discuss how my experience can support {company}.",
        "Thank you for your consideration.",
    ],
    Tone.WARM: [
        "I would be happy to talk about how I could contribute to the team at {company}.",
        "Thank you for taking the time to read my application.",
    ],
    Tone.ENTHUSIASTIC: [
        "I would love the chance to discuss how I can contribute to {company}.",
        "Thank you for your consideration.",
    ],
    Tone.CONCISE: ["I would welcome a conversation about the role.", "Thank you for your time."],
}


def article(phrase: str) -> str:
    return "an" if phrase[:1].lower() in "aeiou" else "a"


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


def _lower_first(text: str) -> str:
    if len(text) > 1 and text[0].isupper() and text[1].islower():
        return text[0].lower() + text[1:]
    return text


def _starts_with_past_verb(text: str) -> bool:
    first = re.split(r"\W+", text.strip(), maxsplit=1)[0].lower()
    return first.endswith("ed") or first in _IRREGULAR_PAST


def achievement_sentence(fact: Fact, pack: FactPack, previous_org: str | None = None) -> Sentence:
    ids = [fact.id] + ([fact.parent_id] if fact.parent_id in pack.by_id else [])
    raw = fact.raw.strip()
    if raw.lower().startswith(("i ", "i'")):
        text = raw
    elif _starts_with_past_verb(raw):
        if fact.org and fact.org == previous_org:
            text = f"I also {_lower_first(raw)}"
        elif fact.parent_id and fact.parent_id.startswith("E") and fact.org:
            text = f"At {fact.org}, I {_lower_first(raw)}"
        elif fact.parent_id and fact.parent_id.startswith("P") and fact.org:
            text = f"In my project {fact.org}, I {_lower_first(raw)}"
        else:
            text = f"I {_lower_first(raw)}"
    else:
        prefix = f"At {fact.org}: " if fact.org else "One example: "
        text = prefix + raw
    return Sentence(text=_sentence(text), kind=C, fact_ids=ids)


def achievement_sentences(facts: list[Fact], pack: FactPack) -> list[Sentence]:
    out: list[Sentence] = []
    previous: str | None = None
    for fact in facts:
        out.append(achievement_sentence(fact, pack, previous))
        previous = fact.org
    return out


def _current_role_sentence(pack: FactPack) -> Sentence | None:
    experiences = [f for f in pack.facts if f.kind == "experience"]
    if not experiences:
        return None
    exp = next((f for f in experiences if f.is_current), experiences[0])
    role = exp.raw.split(" at ", 1)[0]
    lead = "I currently work as" if exp.is_current else "Most recently, I worked as"
    return Sentence(text=f"{lead} {article(role)} {role} at {exp.org}.", kind=C, fact_ids=[exp.id])


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _skills_sentence(selection: Selection, gaps: list[GapItem], limit: int) -> Sentence | None:
    pack = selection.pack
    met_reqs = {g.req_id for g in gaps if g.coverage != Coverage.NOT_COVERED}
    wanted: list[str] = []
    for m in selection.matches:
        if m.requirement.req_id in met_reqs:
            wanted += sorted(m.tech & pack.tech_terms())
    skill_facts: dict[str, str] = {}
    for f in pack.facts:
        if f.kind == "skill":
            for t in f.tech:
                skill_facts.setdefault(t, f.id)
    names = [t for t in dict.fromkeys(wanted) if t in skill_facts][:limit]
    if not names:
        return None
    ids = [skill_facts[n] for n in names]
    return Sentence(
        text=f"My skills in {_join(names)} match what you are looking for in this role.",
        kind=C,
        fact_ids=ids,
    )


def _gap_subject(gap: GapItem, missing_tech: set[str]) -> str:
    if missing_tech:
        return _join(sorted(missing_tech))
    text = gap.requirement_text.strip().rstrip(".")
    return _lower_first(text)


def gap_sentences(
    selection: Selection, gaps: list[GapItem], handling: GapHandling, limit: int = 2
) -> list[Sentence]:
    if handling == GapHandling.OMIT:
        return []
    missing = [g for g in gaps if g.coverage == Coverage.NOT_COVERED and g.kind == "required"][
        :limit
    ]
    if not missing:
        return []
    subjects: list[str] = []
    for gap in missing:
        match = selection.match_for(gap.req_id)
        subjects.append(_gap_subject(gap, match.missing_tech if match else set()))
    if handling == GapHandling.PLACEHOLDER:
        return [
            Sentence(
                text=f"[[ADD: your experience with {subject} — or delete this sentence]]",
                kind=SentenceKind.PLACEHOLDER,
            )
            for subject in subjects
        ]
    joined = " or ".join(subjects) if len(subjects) == 2 else _join(subjects)
    return [
        Sentence(
            text=f"I have not yet worked with {joined} professionally, and I would be glad to "
            "build that experience in this role.",
            kind=SentenceKind.GAP,
        )
    ]


def build_template_letter(
    selection: Selection,
    gaps: list[GapItem],
    options: GenerationOptions,
    *,
    company: str | None,
    title: str | None,
) -> list[Paragraph]:
    pack = selection.pack
    company_txt = company or "your company"
    role_txt = f"the {title} position" if title else "the advertised position"
    tone = options.tone
    achievements = [pack.by_id[a] for a in selection.achievement_ids if a in pack.by_id]

    if options.mode == Mode.MESSAGE:
        sentences = [
            Sentence(text=f"I am applying for {role_txt} at {company_txt}.", kind=G),
        ]
        if achievements:
            sentences.append(achievement_sentence(achievements[0], pack))
        skills = _skills_sentence(selection, gaps, limit=3)
        if skills:
            sentences.append(skills)
        sentences.append(Sentence(text="Thank you for considering my application.", kind=G))
        return [Paragraph(sentences=sentences)]

    n_achievements = 2 if options.length == Length.SHORT else 3
    opening = [Sentence(text=_OPENINGS[tone].format(role=role_txt, company=company_txt), kind=G)]
    current = _current_role_sentence(pack)
    if current:
        opening.append(current)
    body = achievement_sentences(achievements[:n_achievements], pack)
    fit: list[Sentence] = []
    skills = _skills_sentence(selection, gaps, limit=4)
    if skills:
        fit.append(skills)
    fit += gap_sentences(selection, gaps, options.gap_handling)
    closing = [Sentence(text=t.format(company=company_txt), kind=G) for t in _CLOSINGS[tone]]

    paragraphs = [Paragraph(sentences=opening)]
    if body:
        paragraphs.append(Paragraph(sentences=body))
    if fit:
        paragraphs.append(Paragraph(sentences=fit))
    paragraphs.append(Paragraph(sentences=closing))
    return paragraphs
