"""Gap report: combine the model's analysis with the deterministic evidence map."""

from __future__ import annotations

from typing import Any

from jobapp.domain.schemas import Coverage, GapItem
from jobapp.generation.selection import RequirementMatch, Selection


def deterministic_gap_items(selection: Selection) -> list[GapItem]:
    return [_from_match(m) for m in selection.matches]


def _from_match(m: RequirementMatch) -> GapItem:
    return GapItem(
        req_id=m.requirement.req_id,
        kind=m.requirement.kind,
        requirement_text=m.requirement.text,
        coverage=m.coverage,
        fact_ids=m.evidence if m.coverage != Coverage.NOT_COVERED else [],
        note=m.note,
        requirement_db_id=m.requirement.db_id,
    )


def merge_analysis(selection: Selection, llm_items: list[dict[str, Any]]) -> list[GapItem]:
    """Apply guards so the model cannot mark a requirement as met without real evidence."""
    pack = selection.pack
    by_id = {str(item.get("req_id", "")).strip(): item for item in llm_items}
    merged: list[GapItem] = []
    for m in selection.matches:
        base = _from_match(m)
        item = by_id.get(m.requirement.req_id)
        if item is None:
            base.note = base.note or "Not assessed by the model; offline estimate."
            merged.append(base)
            continue
        try:
            coverage = Coverage(str(item.get("coverage", "not_covered")))
        except ValueError:
            coverage = Coverage.NOT_COVERED
        fact_ids = [str(f) for f in item.get("fact_ids", []) if str(f) in pack.by_id]
        note = str(item.get("rationale") or "").strip() or None

        if coverage != Coverage.NOT_COVERED and not fact_ids:
            coverage, note = Coverage.NOT_COVERED, "No supporting fact was cited."
        if m.tech and coverage != Coverage.NOT_COVERED:
            if m.coverage == Coverage.NOT_COVERED:
                coverage = Coverage.NOT_COVERED
                fact_ids = []
                note = m.note
            elif m.coverage == Coverage.PARTIAL and coverage == Coverage.MET:
                coverage, note = Coverage.PARTIAL, m.note
        if coverage == Coverage.NOT_COVERED and m.tech and m.coverage == Coverage.MET:
            coverage = Coverage.PARTIAL
            fact_ids = m.evidence
            note = "Matching technology found in your profile; check the wording."
        merged.append(
            GapItem(
                req_id=m.requirement.req_id,
                kind=m.requirement.kind,
                requirement_text=m.requirement.text,
                coverage=coverage,
                fact_ids=fact_ids,
                note=note,
                requirement_db_id=m.requirement.db_id,
            )
        )
    return merged


def summarize(items: list[GapItem]) -> dict[str, int]:
    counts = {c.value: 0 for c in Coverage}
    for item in items:
        counts[item.coverage.value] += 1
    return counts
