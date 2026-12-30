"""Deterministic applicability evaluator, DAG validator, and reclassification engine."""

from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from ventureos.registry.loader import get_mandatory_document_ids
from ventureos.schemas.models import (
    CanonicalArtifactContract,
    DocumentStatus,
    ManifestItem,
    MasterDocumentDefinition,
    MasterDocumentRegistry,
    QAStatus,
    SelectionValue,
    VentureClassification,
    utc_now_iso,
)

# Extra risk trigger explicitly required for Milestone 001 (T-16):
# Activating `regulated_data` marks privacy, security, legal, compliance, and
# AI-governance documents as REQUIRED and invalidates prior downstream approvals.
REGULATED_DATA_TRIGGER_RULE_KEYS: Set[str] = {
    "personal_data",
    "digital_or_data",
    "data",
    "legal_core",
}


def validate_dependency_dag(definitions: List[MasterDocumentDefinition]) -> List[str]:
    """Return list of cycle error strings; empty list means acyclic DAG."""
    adj: Dict[str, List[str]] = {d.id: list(d.dependencies) for d in definitions}
    state: Dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=visited
    errors: List[str] = []

    def dfs(node: str, path: List[str]) -> None:
        state[node] = 1
        for dep in adj.get(node, []):
            if dep not in adj:
                continue
            dep_state = state.get(dep, 0)
            if dep_state == 1:
                cycle = " -> ".join(path + [dep])
                errors.append(f"Dependency cycle detected: {cycle}")
            elif dep_state == 0:
                dfs(dep, path + [dep])
        state[node] = 2

    for doc_id in adj:
        if state.get(doc_id, 0) == 0:
            dfs(doc_id, [doc_id])
    return errors


def _active_flags(classification: VentureClassification) -> Set[str]:
    flags = {f.strip().lower() for f in classification.flags if f.strip()}
    flags.update(f.strip().lower() for f in classification.risk_flags if f.strip())
    flags.update(t.strip().lower() for t in classification.venture_types if t.strip())
    return flags


def evaluate_definition_applicability(
    defn: MasterDocumentDefinition,
    active_flags: Set[str],
    mandatory_doc_ids: Set[str],
) -> Tuple[SelectionValue, str, bool]:
    """Determine applicability, explicit reason, and canonical-required flag."""
    is_canonical = defn.id in mandatory_doc_ids
    rule_key = defn.activation.rule_key
    rule_spec = defn.activation.rule

    if is_canonical:
        return (
            SelectionValue.REQUIRED,
            f"Mandatory via Canonical Artifact Contract mapping (rule_key={rule_key}).",
            True,
        )

    if rule_spec.rule == "always":
        return (SelectionValue.REQUIRED, f"Core document (rule_key={rule_key}, always).", False)

    if rule_spec.rule == "screen_always":
        matched = sorted(active_flags.intersection(f.lower() for f in rule_spec.any_of))
        if matched:
            return (
                SelectionValue.REQUIRED,
                f"Screen-always rule '{rule_key}' matched flags: {', '.join(matched)}.",
                False,
            )
        return (
            SelectionValue.OPTIONAL,
            f"Screen-always rule '{rule_key}' active for screening; no specific flag matched.",
            False,
        )

    # Milestone 001 explicit `regulated_data` trigger
    if "regulated_data" in active_flags and rule_key in REGULATED_DATA_TRIGGER_RULE_KEYS:
        return (
            SelectionValue.REQUIRED,
            f"Activated by regulated_data risk trigger (rule_key={rule_key}).",
            False,
        )

    # Standard conditional evaluation
    any_of = {f.lower() for f in rule_spec.any_of}
    all_of = {f.lower() for f in rule_spec.all_of}
    matched_any = sorted(active_flags.intersection(any_of))
    all_ok = all(f in active_flags for f in all_of) if all_of else True

    if (any_of and matched_any and all_ok) or (not any_of and all_of and all_ok):
        return (
            SelectionValue.REQUIRED,
            f"Rule '{rule_key}' matched flags: {', '.join(matched_any) or 'all_of satisfied'}.",
            False,
        )

    return (
        SelectionValue.NOT_APPLICABLE,
        f"Rule '{rule_key}' not triggered by current flags; excluded with recorded reason.",
        False,
    )


def instantiate_manifest(
    project_id: str,
    registry: MasterDocumentRegistry,
    contract: CanonicalArtifactContract,
    classification: VentureClassification,
    previous_manifest: Optional[List[ManifestItem]] = None,
) -> List[ManifestItem]:
    """Instantiate all 81 master definitions into a project manifest.

    If `previous_manifest` is provided (reclassification), any document whose
    applicability changed or newly became REQUIRED has its approval and QA
    status invalidated.
    """
    active_flags = _active_flags(classification)
    mandatory_ids = get_mandatory_document_ids(contract)
    prev_by_id: Dict[str, ManifestItem] = (
        {m.document_id: m for m in previous_manifest} if previous_manifest else {}
    )
    now = utc_now_iso()
    items: List[ManifestItem] = []

    for defn in registry.definitions:
        applicability, reason, is_canonical = evaluate_definition_applicability(
            defn, active_flags, mandatory_ids
        )
        prev = prev_by_id.get(defn.id)
        status = prev.status if prev else DocumentStatus.NOT_STARTED
        qa_verdict = prev.qa_verdict if prev else QAStatus.NOT_RUN
        approval_status = prev.approval_status if prev else "PENDING"

        if prev is not None and prev.applicability != applicability:
            # Reclassification changed scope -> invalidate downstream approval/QA
            status = DocumentStatus.NOT_STARTED
            qa_verdict = QAStatus.NOT_RUN
            approval_status = "INVALIDATED_BY_RECLASSIFICATION"
            reason = (
                f"{reason} (changed from {prev.applicability.value} -> "
                f"{applicability.value}; prior approval invalidated)"
            )

        items.append(
            ManifestItem(
                project_id=project_id,
                document_id=defn.id,
                definition_version=registry.version,
                phase=defn.phase,
                applicability=applicability,
                reason=reason,
                override_actor=classification.override_actor,
                status=status,
                evidence_maturity=prev.evidence_maturity if prev else "UNKNOWN",
                owner_role=defn.agent.responsible,
                artifact_version=prev.artifact_version if prev else None,
                qa_verdict=qa_verdict,
                approval_status=approval_status,
                is_canonical_required=is_canonical,
                last_updated=now,
            )
        )
    return items
