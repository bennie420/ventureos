"""Structured Fact Integrity Validator (M003/M004-R).

Protects structured facts and explicitly bound fields:
fact_id, value, unit, currency, period, date, formula, citation_id,
evidence_classification, status, qualification, source_binding.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from pydantic import BaseModel, Field

from ventureos.agents.base import GovernanceViolationError

PROTECTED_FIELDS = (
    "fact_id",
    "value",
    "unit",
    "currency",
    "period",
    "date",
    "formula",
    "citation_id",
    "evidence_classification",
    "status",
    "qualification",
    "source_binding",
)


class ProtectedFact(BaseModel):
    fact_id: str
    value: str
    unit: Optional[str] = None
    currency: Optional[str] = None
    period: Optional[str] = None
    date: Optional[str] = None
    formula: Optional[str] = None
    citation_id: Optional[str] = None
    evidence_classification: str = "UNKNOWN"
    status: Optional[str] = None
    qualification: Optional[str] = None
    source_binding: Optional[str] = None


class FactIntegrityResult(BaseModel):
    ok: bool
    defects: List[Dict[str, str]] = Field(default_factory=list)


def validate_fact_integrity(
    baseline_facts: Sequence[ProtectedFact | Dict[str, Any]],
    candidate_facts: Sequence[ProtectedFact | Dict[str, Any]],
) -> FactIntegrityResult:
    """Compare baseline locked facts against candidate facts after editing."""
    norm_base = [
        f if isinstance(f, ProtectedFact) else ProtectedFact.model_validate(f)
        for f in baseline_facts
    ]
    norm_cand = [
        f if isinstance(f, ProtectedFact) else ProtectedFact.model_validate(f)
        for f in candidate_facts
    ]

    defects: List[Dict[str, str]] = []
    cand_by_id = {f.fact_id: f for f in norm_cand}

    for base in norm_base:
        cand = cand_by_id.get(base.fact_id)
        if cand is None:
            defects.append(
                {
                    "code": "MUTATION_LOCK_VIOLATION",
                    "fact_id": base.fact_id,
                    "field": "fact_id",
                    "message": f"Protected fact '{base.fact_id}' was removed.",
                }
            )
            continue
        for field in PROTECTED_FIELDS:
            b_val = getattr(base, field)
            c_val = getattr(cand, field)
            if b_val != c_val:
                defects.append(
                    {
                        "code": "MUTATION_LOCK_VIOLATION",
                        "fact_id": base.fact_id,
                        "field": field,
                        "message": (
                            f"Protected field '{field}' on '{base.fact_id}' changed "
                            f"from {b_val!r} to {c_val!r}."
                        ),
                    }
                )

    return FactIntegrityResult(ok=len(defects) == 0, defects=defects)


def assert_fact_integrity(
    baseline_facts: Sequence[ProtectedFact | Dict[str, Any]],
    candidate_facts: Sequence[ProtectedFact | Dict[str, Any]],
) -> FactIntegrityResult:
    """Validate fact integrity and raise GovernanceViolationError on any mutation."""
    result = validate_fact_integrity(baseline_facts, candidate_facts)
    if not result.ok:
        summary = "; ".join(d["message"] for d in result.defects[:5])
        raise GovernanceViolationError(f"MUTATION_LOCK_VIOLATION: {summary}")
    return result
