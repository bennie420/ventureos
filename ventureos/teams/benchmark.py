"""Deterministic quality benchmark comparing live output vs. deterministic baseline."""

from __future__ import annotations

from pydantic import BaseModel


class BenchmarkScore(BaseModel):
    label: str
    has_required_headings: bool
    citation_count: int
    unknown_label_count: int
    defect_count: int
    composite_score: float


def score_opportunity_doc(
    label: str,
    markdown_text: str,
    defect_count: int = 0,
) -> BenchmarkScore:
    headings = all(h in markdown_text for h in ("#", "##"))
    cit_count = markdown_text.count("CIT-")
    unk_count = markdown_text.count("UNKNOWN") + markdown_text.count("ASSUMED")
    score = (
        (0.4 if headings else 0.0)
        + min(0.3, cit_count * 0.1)
        + min(0.2, unk_count * 0.1)
        + max(0.0, 0.1 - defect_count * 0.05)
    )
    return BenchmarkScore(
        label=label,
        has_required_headings=headings,
        citation_count=cit_count,
        unknown_label_count=unk_count,
        defect_count=defect_count,
        composite_score=round(score, 3),
    )
