"""Load Master Document Registry and Canonical Artifact Contract as separate structures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Set, Tuple

from ventureos.schemas.models import (
    CanonicalArtifactContract,
    MasterDocumentRegistry,
)

DEFAULT_SNAPSHOT_DIR = Path(__file__).resolve().parents[2] / "original_skill_snapshot"
REGISTRY_FILENAME = "VENTUREOS_MASTER_DOCUMENT_REGISTRY_v1.1.json"
CONTRACT_FILENAME = "CANONICAL_SKILL_ARTIFACT_CONTRACT.json"


def load_master_registry(path: str | Path | None = None) -> MasterDocumentRegistry:
    """Load the immutable 81-definition Master Document Registry."""
    target = Path(path) if path else DEFAULT_SNAPSHOT_DIR / REGISTRY_FILENAME
    raw = json.loads(target.read_text(encoding="utf-8"))
    return MasterDocumentRegistry.model_validate(raw)


def load_canonical_contract(path: str | Path | None = None) -> CanonicalArtifactContract:
    """Load the separate 25-output Canonical Skill Artifact Contract."""
    target = Path(path) if path else DEFAULT_SNAPSHOT_DIR / CONTRACT_FILENAME
    raw = json.loads(target.read_text(encoding="utf-8"))
    return CanonicalArtifactContract.model_validate(raw)


def load_contracts(
    snapshot_dir: str | Path | None = None,
) -> Tuple[MasterDocumentRegistry, CanonicalArtifactContract]:
    """Convenience helper returning both immutable structures separately."""
    base = Path(snapshot_dir) if snapshot_dir else DEFAULT_SNAPSHOT_DIR
    return (
        load_master_registry(base / REGISTRY_FILENAME),
        load_canonical_contract(base / CONTRACT_FILENAME),
    )


def get_mandatory_document_ids(contract: CanonicalArtifactContract) -> Set[str]:
    """Return the union of DOC-XXX IDs mapped to required, non-excludable skill artifacts."""
    mandatory: Set[str] = set()
    for art in contract.artifacts:
        if art.required and not art.exclusion_allowed:
            mandatory.update(art.mapped_document_ids)
    return mandatory
