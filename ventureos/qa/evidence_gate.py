"""Machine-readable Evidence Governance & Readiness states (M003 v1.1)."""

from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class EvidenceClassification(str, Enum):
    VERIFIED = "VERIFIED"
    FOUNDER_INPUT = "FOUNDER_INPUT"
    ASSUMED = "ASSUMED"
    UNKNOWN = "UNKNOWN"
    CONFLICTED = "CONFLICTED"


class DocumentReadiness(str, Enum):
    STRUCTURALLY_VALID = "STRUCTURALLY_VALID"
    EVIDENCE_INCOMPLETE = "EVIDENCE_INCOMPLETE"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    READY_FOR_PHASE_GATE = "READY_FOR_PHASE_GATE"


class EvidenceClaim(BaseModel):
    claim_id: str
    text: str
    classification: EvidenceClassification
    source_ref: Optional[str] = None
    citation_id: Optional[str] = None
    is_quantitative: bool = False
    conflicts_with: List[str] = Field(default_factory=list)


class EvidenceGateResult(BaseModel):
    readiness: DocumentReadiness
    defects: List[str] = Field(default_factory=list)
    counts: dict = Field(default_factory=dict)


def evaluate_evidence_claims(claims: List[EvidenceClaim]) -> EvidenceGateResult:
    """Evaluate evidence governance rules without upgrading founder inputs or hiding conflicts."""
    defects: List[str] = []
    counts = {c.value: 0 for c in EvidenceClassification}

    for claim in claims:
        counts[claim.classification.value] += 1
        if claim.classification == EvidenceClassification.VERIFIED and not claim.citation_id:
            defects.append(f"VERIFIED claim '{claim.claim_id}' is missing citation_id.")
        if claim.classification == EvidenceClassification.FOUNDER_INPUT and claim.citation_id is None:
            # Founder inputs remain FOUNDER_INPUT; never auto-upgraded to VERIFIED.
            pass
        if claim.classification == EvidenceClassification.CONFLICTED:
            defects.append(
                f"CONFLICTED claim '{claim.claim_id}' requires founder/research resolution."
            )
        if claim.is_quantitative and claim.classification == EvidenceClassification.VERIFIED and not claim.source_ref:
            defects.append(
                f"Quantitative VERIFIED claim '{claim.claim_id}' lacks source_ref."
            )

    if any(d.startswith("VERIFIED claim") or d.startswith("Quantitative VERIFIED") for d in defects):
        readiness = DocumentReadiness.EVIDENCE_INCOMPLETE
    elif counts[EvidenceClassification.CONFLICTED.value] > 0:
        readiness = DocumentReadiness.REVIEW_REQUIRED
    elif counts[EvidenceClassification.UNKNOWN.value] > 0 or counts[EvidenceClassification.ASSUMED.value] > 0:
        readiness = DocumentReadiness.STRUCTURALLY_VALID
    else:
        readiness = DocumentReadiness.READY_FOR_PHASE_GATE

    return EvidenceGateResult(readiness=readiness, defects=defects, counts=counts)
