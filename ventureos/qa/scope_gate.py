"""Milestone 001 deterministic scope validator + read-only Critic interface.

NOTE: The M001 Critic is strictly a read-only interface stub (`INTERFACE_ONLY_NOT_AI_REVIEW`).
It is NOT a completed independent AI review. Full ADK Critic execution is scheduled for M002.
"""

from __future__ import annotations

from typing import List, Protocol

from ventureos.registry.evaluator import validate_dependency_dag
from ventureos.registry.loader import get_mandatory_document_ids
from ventureos.schemas.models import (
    CanonicalArtifactContract,
    ManifestItem,
    MasterDocumentRegistry,
    QADefect,
    QAStatus,
    ScopeGateResult,
    SelectionValue,
)


class ScopeCriticProtocol(Protocol):
    """Read-only interface for a future independent Critic agent (M002)."""

    def review_scope(
        self,
        manifest: List[ManifestItem],
        deterministic_result: ScopeGateResult,
    ) -> ScopeGateResult: ...


class ReadOnlyScopeCriticInterface:
    """M001 read-only stub. Does NOT perform AI review or mutate state."""

    def review_scope(
        self,
        manifest: List[ManifestItem],
        deterministic_result: ScopeGateResult,
    ) -> ScopeGateResult:
        _ = len(manifest)  # read-only inspection only
        return deterministic_result.model_copy(
            update={"critic_interface_status": "INTERFACE_ONLY_NOT_AI_REVIEW"}
        )


def validate_scope(
    project_id: str,
    manifest_version: int,
    registry: MasterDocumentRegistry,
    contract: CanonicalArtifactContract,
    manifest: List[ManifestItem],
) -> ScopeGateResult:
    """Run deterministic Milestone 001 scope gate checks."""
    defects: List[QADefect] = []
    open_questions: List[str] = []

    manifest_by_id = {item.document_id: item for item in manifest}
    expected_ids = {d.id for d in registry.definitions}
    mandatory_doc_ids = get_mandatory_document_ids(contract)

    # 1. No silent deletions: all 81 master definitions must exist in manifest
    missing_defs = sorted(expected_ids - set(manifest_by_id.keys()))
    for doc_id in missing_defs:
        defects.append(
            QADefect(
                code="MISSING_DEFINITION",
                severity="BLOCKER",
                document_id=doc_id,
                message=f"Master definition {doc_id} is missing from project manifest.",
            )
        )

    # 2. T-17: Mandatory original-skill outputs cannot be silently excluded
    for doc_id in sorted(mandatory_doc_ids):
        item = manifest_by_id.get(doc_id)
        if item is None:
            defects.append(
                QADefect(
                    code="MANDATORY_CANONICAL_OUTPUT_MISSING",
                    severity="BLOCKER",
                    document_id=doc_id,
                    message=f"Mandatory canonical output document {doc_id} is missing.",
                )
            )
        elif item.applicability != SelectionValue.REQUIRED:
            defects.append(
                QADefect(
                    code="MANDATORY_CANONICAL_OUTPUT_EXCLUDED",
                    severity="BLOCKER",
                    document_id=doc_id,
                    message=(
                        f"Mandatory canonical output document {doc_id} cannot be "
                        f"{item.applicability.value}; must remain REQUIRED."
                    ),
                )
            )

    # 3. T-04: No NOT_APPLICABLE or DEFERRED without an explicit reason
    for item in manifest:
        if item.applicability in (SelectionValue.NOT_APPLICABLE, SelectionValue.DEFERRED):
            if not item.reason or not item.reason.strip():
                defects.append(
                    QADefect(
                        code="EXCLUSION_WITHOUT_REASON",
                        severity="BLOCKER",
                        document_id=item.document_id,
                        message=(
                            f"Document {item.document_id} marked {item.applicability.value} "
                            "without a non-empty reason."
                        ),
                    )
                )

    # 4. Dependency DAG must be acyclic
    for cycle_err in validate_dependency_dag(registry.definitions):
        defects.append(
            QADefect(code="DEPENDENCY_CYCLE", severity="BLOCKER", message=cycle_err)
        )

    if any(d.severity == "BLOCKER" for d in defects):
        status = QAStatus.FAIL
    else:
        status = QAStatus.PASS

    open_questions.append(
        "M001 Critic ran as a read-only interface stub; independent AI Critic review is scheduled for M002."
    )

    base_result = ScopeGateResult(
        project_id=project_id,
        manifest_version=manifest_version,
        deterministic_status=status,
        critic_interface_status="INTERFACE_ONLY_NOT_AI_REVIEW",
        defects=defects,
        open_questions=open_questions,
    )
    return ReadOnlyScopeCriticInterface().review_scope(manifest, base_result)


def render_scope_report_markdown(
    project_id: str,
    manifest: List[ManifestItem],
    result: ScopeGateResult,
) -> str:
    """Emit a deterministic Markdown Scope Report for founder review."""
    counts = {v.value: 0 for v in SelectionValue}
    for item in manifest:
        counts[item.applicability.value] = counts.get(item.applicability.value, 0) + 1

    lines = [
        f"# VentureOS Scope Report — {project_id}",
        "",
        f"- **Manifest Version:** `{result.manifest_version}`",
        f"- **Deterministic Gate:** `{result.deterministic_status.value}`",
        f"- **Critic Status:** `{result.critic_interface_status}`",
        f"- **Total Definitions:** `{len(manifest)}`",
        f"- **Breakdown:** REQUIRED=`{counts['REQUIRED']}`, OPTIONAL=`{counts['OPTIONAL']}`, "
        f"DEFERRED=`{counts['DEFERRED']}`, NOT_APPLICABLE=`{counts['NOT_APPLICABLE']}`",
        "",
        "## Defects",
    ]
    if not result.defects:
        lines.append("- None")
    else:
        for d in result.defects:
            doc_ref = f" ({d.document_id})" if d.document_id else ""
            lines.append(f"- **[{d.severity}] {d.code}**{doc_ref}: {d.message}")

    lines.extend(["", "## Open Questions"])
    for q in result.open_questions:
        lines.append(f"- {q}")

    return "\n".join(lines) + "\n"
