"""Structural heuristic check — NOT an AI quality benchmark.

Counts headings, 'CIT-' substrings, and 'UNKNOWN'/'ASSUMED' labels only.
Never cite these scores as proof of factual accuracy, reasoning, or AI quality.
"""

from __future__ import annotations

from pydantic import BaseModel

HEURISTIC_METHODOLOGY_LABEL = "STRUCTURAL_HEURISTIC_ONLY_NOT_AI_QUALITY"


class BenchmarkScore(BaseModel):
    label: str
    has_required_headings: bool
    citation_count: int
    unknown_label_count: int
    defect_count: int
    composite_score: float
    methodology: str = HEURISTIC_METHODOLOGY_LABEL
    is_ai_quality_score: bool = False


def score_opportunity_doc(
    label: str,
    markdown_text: str,
    defect_count: int = 0,
) -> BenchmarkScore:
    """Compute a structural heuristic score (NOT an AI quality evaluation)."""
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
        methodology=HEURISTIC_METHODOLOGY_LABEL,
        is_ai_quality_score=False,
    )
