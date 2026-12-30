"""Machine-readable Evidence Governance & Readiness states (M003/M004-R)."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel, Field

from ventureos.schemas.models import (
    EvidenceClassification,
    EvidenceMaturity,
    map_classification_to_maturity,
    map_maturity_to_classification,
)
from ventureos.teams.provenance import sha256_text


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
    fabricated_citation_ids: List[str] = Field(default_factory=list)
    invalid_bindings: List[str] = Field(default_factory=list)


__all__ = [
    "DocumentReadiness",
    "EvidenceClaim",
    "EvidenceClassification",
    "EvidenceGateResult",
    "EvidenceMaturity",
    "evaluate_evidence_claims",
    "map_classification_to_maturity",
    "map_maturity_to_classification",
    "validate_evidence_package",
]


def evaluate_evidence_claims(
    claims: List[EvidenceClaim],
    *,
    known_citation_ids: Optional[Set[str]] = None,
) -> EvidenceGateResult:
    """Evaluate evidence governance rules without upgrading founder inputs or hiding conflicts."""
    defects: List[str] = []
    fabricated: List[str] = []
    counts = {c.value: 0 for c in EvidenceClassification}

    for claim in claims:
        counts[claim.classification.value] += 1
        if claim.conflicts_with and claim.classification != EvidenceClassification.CONFLICTED:
            defects.append(
                f"CONFLICTED claim '{claim.claim_id}' lists conflicts_with={claim.conflicts_with} "
                f"but is classified as '{claim.classification.value}'."
            )
        if claim.classification == EvidenceClassification.VERIFIED and not claim.citation_id:
            defects.append(f"VERIFIED claim '{claim.claim_id}' is missing citation_id.")
        if claim.citation_id and known_citation_ids is not None and claim.citation_id not in known_citation_ids:
            defects.append(
                f"FABRICATED_CITATION: claim '{claim.claim_id}' references unknown citation_id "
                f"'{claim.citation_id}'."
            )
            if claim.citation_id not in fabricated:
                fabricated.append(claim.citation_id)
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

    if any(
        d.startswith("VERIFIED claim")
        or d.startswith("Quantitative VERIFIED")
        or d.startswith("FABRICATED_CITATION:")
        for d in defects
    ):
        readiness = DocumentReadiness.EVIDENCE_INCOMPLETE
    elif counts[EvidenceClassification.CONFLICTED.value] > 0 or any(
        d.startswith("CONFLICTED claim") for d in defects
    ):
        readiness = DocumentReadiness.REVIEW_REQUIRED
    elif counts[EvidenceClassification.UNKNOWN.value] > 0 or counts[EvidenceClassification.ASSUMED.value] > 0:
        readiness = DocumentReadiness.STRUCTURALLY_VALID
    else:
        readiness = DocumentReadiness.READY_FOR_PHASE_GATE

    return EvidenceGateResult(
        readiness=readiness,
        defects=defects,
        counts=counts,
        fabricated_citation_ids=fabricated,
    )


def _get_attr(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _extract_claims_and_citations_from_package(
    package: Any,
) -> tuple[List[EvidenceClaim], List[str], Dict[str, str]]:
    """Extract normalized EvidenceClaim records and referenced citation_ids from a ResearchPackage."""
    claims: List[EvidenceClaim] = []
    referenced_cits: List[str] = []
    claim_source_refs: Dict[str, str] = {}

    findings = list(_get_attr(package, "findings", []) or [])
    for idx, finding in enumerate(findings, start=1):
        if not isinstance(finding, dict):
            continue

        for cit in finding.get("citations", []) or []:
            if isinstance(cit, dict) and cit.get("citation_id"):
                cid = str(cit["citation_id"])
                referenced_cits.append(cid)
                if cit.get("claim_id") and cit.get("url_or_ref"):
                    claim_source_refs[str(cit["claim_id"])] = str(cit["url_or_ref"])

        raw_claims = finding.get("classified_claims") or finding.get("claims") or []
        for c_idx, rc in enumerate(raw_claims, start=1):
            if not isinstance(rc, dict):
                continue
            claim_id = str(rc.get("claim_id") or f"PKG-{idx:02d}-{c_idx:02d}")
            raw_cls = rc.get("classification") or rc.get("evidence_class") or "UNKNOWN"
            conflicts_with = list(rc.get("conflicts_with") or [])
            cls = map_maturity_to_classification(
                raw_cls,
                is_founder_input=bool(rc.get("is_founder_input", False)),
                is_conflicted=bool(conflicts_with) or str(raw_cls).strip().upper() == "CONFLICTED",
            )
            cids: List[str] = []
            if rc.get("citation_id"):
                cids.append(str(rc["citation_id"]))
            for cid in rc.get("citation_ids") or []:
                if cid and str(cid) not in cids:
                    cids.append(str(cid))
            referenced_cits.extend(cids)
            source_ref = rc.get("source_ref") or rc.get("source_id") or claim_source_refs.get(claim_id)
            claims.append(
                EvidenceClaim(
                    claim_id=claim_id,
                    text=str(rc.get("text") or rc.get("statement") or rc.get("note") or ""),
                    classification=cls,
                    source_ref=source_ref,
                    citation_id=cids[0] if cids else None,
                    is_quantitative=bool(rc.get("is_quantitative", False)),
                    conflicts_with=conflicts_with,
                )
            )

        if not raw_claims and ("claim_id" in finding or "citation_id" in finding or "citation_ids" in finding):
            claim_id = str(finding.get("claim_id") or f"PKG-{idx:02d}")
            raw_cls = finding.get("classification") or finding.get("evidence_class") or "UNKNOWN"
            conflicts_with = list(finding.get("conflicts_with") or [])
            cls = map_maturity_to_classification(
                raw_cls,
                is_founder_input=bool(finding.get("is_founder_input", False)),
                is_conflicted=bool(conflicts_with) or str(raw_cls).strip().upper() == "CONFLICTED",
            )
            cids = []
            if finding.get("citation_id"):
                cids.append(str(finding["citation_id"]))
            for cid in finding.get("citation_ids") or []:
                if cid and str(cid) not in cids:
                    cids.append(str(cid))
            referenced_cits.extend(cids)
            claims.append(
                EvidenceClaim(
                    claim_id=claim_id,
                    text=str(finding.get("text") or finding.get("statement") or finding.get("note") or ""),
                    classification=cls,
                    source_ref=finding.get("source_ref") or finding.get("source_id") or claim_source_refs.get(claim_id),
                    citation_id=cids[0] if cids else None,
                    is_quantitative=bool(finding.get("is_quantitative", False)),
                    conflicts_with=conflicts_with,
                )
            )

    return claims, referenced_cits, claim_source_refs


def validate_evidence_package(
    package: Any,
    known_citation_ids: Optional[Set[str]] = None,
    known_source_sha256s: Optional[Set[str]] = None,
) -> EvidenceGateResult:
    """Validate a ResearchPackage against known Blackboard citation IDs and source SHA-256s.

    Rejects:
    - ``self_certified_verified=True``
    - Any unsupported ``VERIFIED`` claim (missing ``citation_id`` or quantitative missing ``source_ref``)
    - Any fabricated/unregistered ``CIT-*`` (or other) ``citation_id`` when ``known_citation_ids`` is provided
    - Any invalid ``passage_binding`` digest or unknown ``source_sha256`` when ``known_source_sha256s`` is provided
    """
    claims, referenced_cits, _ = _extract_claims_and_citations_from_package(package)
    base_result = evaluate_evidence_claims(claims, known_citation_ids=known_citation_ids)

    defects = list(base_result.defects)
    fabricated = list(base_result.fabricated_citation_ids)
    invalid_bindings: List[str] = []
    counts = dict(base_result.counts)

    if bool(_get_attr(package, "self_certified_verified", False)):
        defects.append(
            "SELF_CERTIFICATION_VIOLATION: ResearchPackage must never set self_certified_verified=True."
        )

    bindings = list(_get_attr(package, "passage_bindings", []) or [])
    for b in bindings:
        if not isinstance(b, dict):
            b = b.model_dump() if hasattr(b, "model_dump") else {}
        claim_id = str(b.get("claim_id") or "<unknown>")
        quote = b.get("verbatim_quote")
        p_sha = b.get("passage_sha256")
        s_sha = b.get("source_sha256")
        b_cit = b.get("citation_id")

        if b_cit:
            referenced_cits.append(str(b_cit))

        if not quote or not p_sha or sha256_text(str(quote)) != p_sha:
            defects.append(
                f"INVALID_PASSAGE_BINDING: claim '{claim_id}' has missing or mismatched passage_sha256."
            )
            if claim_id not in invalid_bindings:
                invalid_bindings.append(claim_id)

        if known_source_sha256s is not None:
            if not s_sha or s_sha not in known_source_sha256s:
                defects.append(
                    f"UNKNOWN_SOURCE_SHA256: binding for claim '{claim_id}' references "
                    f"unregistered or missing source_sha256 '{s_sha}'."
                )
                if claim_id not in invalid_bindings:
                    invalid_bindings.append(claim_id)

    if known_citation_ids is not None:
        for cid in referenced_cits:
            if cid not in known_citation_ids and cid not in fabricated:
                defects.append(
                    f"FABRICATED_CITATION: package references unknown citation_id '{cid}'."
                )
                fabricated.append(cid)

    has_incomplete = any(
        d.startswith(prefix)
        for d in defects
        for prefix in (
            "VERIFIED claim",
            "Quantitative VERIFIED",
            "FABRICATED_CITATION:",
            "SELF_CERTIFICATION_VIOLATION:",
            "INVALID_PASSAGE_BINDING:",
            "UNKNOWN_SOURCE_SHA256:",
        )
    )
    if has_incomplete:
        readiness = DocumentReadiness.EVIDENCE_INCOMPLETE
    elif counts.get(EvidenceClassification.CONFLICTED.value, 0) > 0 or any(
        d.startswith("CONFLICTED claim") for d in defects
    ):
        readiness = DocumentReadiness.REVIEW_REQUIRED
    elif (
        counts.get(EvidenceClassification.UNKNOWN.value, 0) > 0
        or counts.get(EvidenceClassification.ASSUMED.value, 0) > 0
        or bool(_get_attr(package, "gaps", []))
    ):
        readiness = DocumentReadiness.STRUCTURALLY_VALID
    else:
        readiness = DocumentReadiness.READY_FOR_PHASE_GATE

    return EvidenceGateResult(
        readiness=readiness,
        defects=defects,
        counts=counts,
        fabricated_citation_ids=fabricated,
        invalid_bindings=invalid_bindings,
    )
