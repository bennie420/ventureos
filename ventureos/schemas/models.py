"""Pydantic v2 models matching VENTUREOS_MASTER_DOCUMENT_REGISTRY_v1.1.json
and CANONICAL_SKILL_ARTIFACT_CONTRACT.json as separate structures.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SelectionValue(str, Enum):
    REQUIRED = "REQUIRED"
    OPTIONAL = "OPTIONAL"
    DEFERRED = "DEFERRED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class DocumentStatus(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    RESEARCHING = "RESEARCHING"
    RESEARCH_BLOCKED = "RESEARCH_BLOCKED"
    READY_TO_DRAFT = "READY_TO_DRAFT"
    DRAFTING = "DRAFTING"
    EDITING = "EDITING"
    QA_REVIEW = "QA_REVIEW"
    REVISION_REQUIRED = "REVISION_REQUIRED"
    APPROVED = "APPROVED"
    FOUNDER_REVIEW = "FOUNDER_REVIEW"
    FINALIZED = "FINALIZED"
    BLOCKED = "BLOCKED"


class EvidenceMaturity(str, Enum):
    VERIFIED = "VERIFIED"
    SUPPORTED = "SUPPORTED"
    INFERRED = "INFERRED"
    ASSUMED = "ASSUMED"
    UNKNOWN = "UNKNOWN"


class QAStatus(str, Enum):
    NOT_RUN = "NOT_RUN"
    PASS = "PASS"
    FAIL = "FAIL"
    BLOCKED = "BLOCKED"


class ActivationRuleSpec(BaseModel):
    model_config = ConfigDict(extra="allow")

    all_of: List[str] = Field(default_factory=list)
    any_of: List[str] = Field(default_factory=list)
    rule: str = "conditional"


class DefinitionActivation(BaseModel):
    model_config = ConfigDict(extra="allow")

    rule_key: str
    rule: ActivationRuleSpec
    default: str = "REQUIRED"
    exclude_only_with_reason: bool = True


class DefinitionSpecification(BaseModel):
    model_config = ConfigDict(extra="allow")

    purpose: str
    required_sections: List[str] = Field(default_factory=list)
    output_format: str = "markdown"
    minimum_quality: str = ""


class DefinitionResearch(BaseModel):
    model_config = ConfigDict(extra="allow")

    questions: List[str] = Field(default_factory=list)
    source_priority: List[str] = Field(default_factory=list)
    no_fabrication: bool = True


class DefinitionEvidence(BaseModel):
    model_config = ConfigDict(extra="allow")

    required: List[str] = Field(default_factory=list)
    completion_requires_real_world_proof: bool = False


class DefinitionAcceptance(BaseModel):
    model_config = ConfigDict(extra="allow")

    checks: List[str] = Field(default_factory=list)
    independent_critic_required: bool = True
    deterministic_gate_required: bool = True


class DefinitionAgent(BaseModel):
    model_config = ConfigDict(extra="allow")

    responsible: str = "Researcher"
    researcher: str = "Researcher"
    drafter: str = "Writer"
    editor: str = "Editor"
    reviewer: str = "Critic"
    phase_authority: str = "Workflow Engine"


class DefinitionLegalIP(BaseModel):
    model_config = ConfigDict(extra="allow")

    required: bool = False
    status: str = "NOT_ASSESSED"
    human_professional_review_for_legal_conclusions: bool = True
    cannot_auto_certify: bool = True


class DefinitionStateTemplate(BaseModel):
    model_config = ConfigDict(extra="allow")

    selection: str = "NOT_ASSESSED"
    document_status: str = "NOT_STARTED"
    evidence_maturity: str = "UNKNOWN"
    qa_status: str = "NOT_RUN"
    approval: str = "PENDING"


class MasterDocumentDefinition(BaseModel):
    """Exact schema matching entries in registry['definitions'] (DOC-001..DOC-081)."""

    model_config = ConfigDict(extra="allow")

    id: str
    title: str
    category: str
    phase: str
    activation: DefinitionActivation
    specification: DefinitionSpecification
    research: DefinitionResearch
    evidence: DefinitionEvidence
    acceptance: DefinitionAcceptance
    dependencies: List[str] = Field(default_factory=list)
    agent: DefinitionAgent
    legal_ip_review: DefinitionLegalIP
    state_template: DefinitionStateTemplate


class MasterDocumentRegistry(BaseModel):
    """Immutable Master Document Registry loaded from VENTUREOS_MASTER_DOCUMENT_REGISTRY_v1.1.json."""

    model_config = ConfigDict(extra="allow")

    registry_id: str
    version: str
    status: str
    description: str = ""
    phase_contract: str | List[str] = "phase_0..phase_7"
    master_immutable_per_project: bool = True
    project_manifest_must_include_all_entries: bool = True
    selection_values: List[str] = Field(default_factory=list)
    document_status_values: List[str] = Field(default_factory=list)
    evidence_maturity_values: List[str] = Field(default_factory=list)
    activation_rules: Dict[str, ActivationRuleSpec] = Field(default_factory=dict)
    definitions: List[MasterDocumentDefinition]
    global_skill_gates: Dict[str, Any] = Field(default_factory=dict)


class CanonicalArtifactSpec(BaseModel):
    """Exact schema matching entries in CANONICAL_SKILL_ARTIFACT_CONTRACT.json['artifacts']."""

    model_config = ConfigDict(extra="allow")

    canonical_path: str
    phase: str
    required: bool = True
    mapped_document_ids: List[str] = Field(default_factory=list)
    original_specification_text: str
    skill_manifest_gap_identified: str = ""
    source_references: List[str] = Field(default_factory=list)
    approval_policy: str = "REQUIRED_BY_SKILL"
    exclusion_allowed: bool = False
    validation_status: str = "SPEC_CAPTURED_NOT_RUNTIME_TESTED"


class CanonicalArtifactContract(BaseModel):
    """Separate Canonical Artifact Contract (25 mandatory original-skill outputs)."""

    model_config = ConfigDict(extra="allow")

    source_skill: str
    artifacts: List[CanonicalArtifactSpec]
    global_gates: Dict[str, Any] = Field(default_factory=dict)


class SourceDocument(BaseModel):
    id: str
    project_id: str
    filename: str
    path: str
    sha256: str
    size_bytes: int
    extraction_status: str = "INGESTED"  # INGESTED | EXCLUDED | ERROR
    exclusion_reason: Optional[str] = None
    ingested_at: str = Field(default_factory=utc_now_iso)


class VentureClassification(BaseModel):
    project_id: str
    venture_types: List[str] = Field(default_factory=list)
    geography: str = "US"
    stage: str = "pre_seed_discovery"
    flags: List[str] = Field(default_factory=list)
    risk_flags: List[str] = Field(default_factory=list)
    confidence: float = 0.0
    founder_override: bool = False
    override_actor: Optional[str] = None
    rationale: str = ""
    classified_at: str = Field(default_factory=utc_now_iso)


class ManifestItem(BaseModel):
    project_id: str
    document_id: str
    definition_version: str
    phase: str
    applicability: SelectionValue
    reason: str
    override_actor: Optional[str] = None
    status: DocumentStatus = DocumentStatus.NOT_STARTED
    evidence_maturity: EvidenceMaturity = EvidenceMaturity.UNKNOWN
    owner_role: str = "Researcher"
    artifact_version: Optional[str] = None
    qa_verdict: QAStatus = QAStatus.NOT_RUN
    approval_status: str = "PENDING"
    is_canonical_required: bool = False
    last_updated: str = Field(default_factory=utc_now_iso)


class CitationRecord(BaseModel):
    citation_id: str
    claim_id: str
    source_type: str
    url_or_ref: str
    retrieved_at: str = Field(default_factory=utc_now_iso)
    verification_status: str = "UNKNOWN"
    exact_note: str = ""


class DecisionRecord(BaseModel):
    dec_id: str
    project_id: str
    date: str = Field(default_factory=utc_now_iso)
    phase: str = "phase_0"
    status: str = "PROVISIONAL"  # LOCKED | PROVISIONAL | SUPERSEDED
    decision: str
    options_rejected: List[str] = Field(default_factory=list)
    citation_ids: List[str] = Field(default_factory=list)
    owner: str = "executive"
    supersedes_id: Optional[str] = None
    review_trigger: str = ""


class QADefect(BaseModel):
    code: str
    severity: str = "BLOCKER"  # BLOCKER | WARNING
    document_id: Optional[str] = None
    message: str


class ScopeGateResult(BaseModel):
    project_id: str
    manifest_version: int
    deterministic_status: QAStatus
    critic_interface_status: str = "INTERFACE_ONLY_NOT_AI_REVIEW"
    defects: List[QADefect] = Field(default_factory=list)
    open_questions: List[str] = Field(default_factory=list)
    checked_at: str = Field(default_factory=utc_now_iso)


class EventRecord(BaseModel):
    project_id: str
    timestamp: str = Field(default_factory=utc_now_iso)
    actor: str
    action: str
    payload: Dict[str, Any] = Field(default_factory=dict)
