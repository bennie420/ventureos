"""Transactional SQLite (WAL) Blackboard for VentureOS Milestone 001."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from ventureos.schemas.models import (
    CanonicalArtifactContract,
    CitationRecord,
    DecisionRecord,
    EventRecord,
    ManifestItem,
    MasterDocumentRegistry,
    ScopeGateResult,
    SourceDocument,
    VentureClassification,
    utc_now_iso,
)

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    manifest_version INTEGER NOT NULL DEFAULT 0,
    phase TEXT NOT NULL DEFAULT 'phase_0',
    status TEXT NOT NULL DEFAULT 'INITIALIZED',
    registry_version TEXT,
    contract_source TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_documents (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    extraction_status TEXT NOT NULL,
    exclusion_reason TEXT,
    ingested_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS classifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS registry_definitions (
    registry_version TEXT NOT NULL,
    document_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (registry_version, document_id)
);

CREATE TABLE IF NOT EXISTS canonical_artifacts (
    source_skill TEXT NOT NULL,
    canonical_path TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (source_skill, canonical_path)
);

CREATE TABLE IF NOT EXISTS manifest_items (
    project_id TEXT NOT NULL,
    manifest_version INTEGER NOT NULL,
    document_id TEXT NOT NULL,
    applicability TEXT NOT NULL,
    reason TEXT NOT NULL,
    override_actor TEXT,
    status TEXT NOT NULL,
    evidence_maturity TEXT NOT NULL,
    owner_role TEXT NOT NULL,
    artifact_version TEXT,
    qa_verdict TEXT NOT NULL,
    approval_status TEXT NOT NULL,
    is_canonical_required INTEGER NOT NULL DEFAULT 0,
    last_updated TEXT NOT NULL,
    PRIMARY KEY (project_id, manifest_version, document_id),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS citations (
    citation_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, citation_id),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS decisions (
    dec_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, dec_id),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS qa_verdicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    manifest_version INTEGER NOT NULL,
    deterministic_status TEXT NOT NULL,
    critic_interface_status TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS tasks (
    idempotency_key TEXT NOT NULL,
    project_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    phase TEXT NOT NULL,
    role_key TEXT NOT NULL,
    expert_id TEXT NOT NULL,
    skill_id TEXT,
    task_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, idempotency_key),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS artifacts (
    project_id TEXT NOT NULL,
    phase TEXT NOT NULL,
    artifact_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    content TEXT NOT NULL,
    qa_status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, phase, artifact_path, sha256),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
"""


def _payload_hash(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class BlackboardDB:
    """SQLite (WAL) Blackboard with atomic transactions and append-only event log."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "BlackboardDB":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def append_event(self, event: EventRecord) -> None:
        payload_json = json.dumps(event.payload, sort_keys=True, default=str)
        self._conn.execute(
            """
            INSERT INTO events (project_id, timestamp, actor, action, payload_json, payload_hash)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                event.project_id,
                event.timestamp,
                event.actor,
                event.action,
                payload_json,
                _payload_hash(event.payload),
            ),
        )

    def create_project(
        self,
        project_id: str,
        name: str,
        registry_version: Optional[str] = None,
        contract_source: Optional[str] = None,
    ) -> None:
        now = utc_now_iso()
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO projects
                (id, name, manifest_version, phase, status, registry_version, contract_source, created_at, updated_at)
                VALUES (?, ?, 0, 'phase_0', 'INITIALIZED', ?, ?, ?, ?)
                """,
                (project_id, name, registry_version, contract_source, now, now),
            )
            self.append_event(
                EventRecord(
                    project_id=project_id,
                    actor="system",
                    action="PROJECT_CREATED",
                    payload={"name": name, "registry_version": registry_version},
                )
            )

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        row = self._conn.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        return dict(row) if row else None

    def store_registry(self, registry: MasterDocumentRegistry) -> None:
        with self._conn:
            for defn in registry.definitions:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO registry_definitions
                    (registry_version, document_id, payload_json)
                    VALUES (?, ?, ?)
                    """,
                    (registry.version, defn.id, defn.model_dump_json()),
                )

    def store_canonical_contract(self, contract: CanonicalArtifactContract) -> None:
        with self._conn:
            for art in contract.artifacts:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO canonical_artifacts
                    (source_skill, canonical_path, payload_json)
                    VALUES (?, ?, ?)
                    """,
                    (contract.source_skill, art.canonical_path, art.model_dump_json()),
                )

    def save_source_document(self, doc: SourceDocument) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO source_documents
                (id, project_id, filename, path, sha256, size_bytes, extraction_status, exclusion_reason, ingested_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc.id,
                    doc.project_id,
                    doc.filename,
                    doc.path,
                    doc.sha256,
                    doc.size_bytes,
                    doc.extraction_status,
                    doc.exclusion_reason,
                    doc.ingested_at,
                ),
            )
            self.append_event(
                EventRecord(
                    project_id=doc.project_id,
                    actor="ingestion_service",
                    action="SOURCE_INGESTED",
                    payload={
                        "source_id": doc.id,
                        "filename": doc.filename,
                        "sha256": doc.sha256,
                        "extraction_status": doc.extraction_status,
                        "exclusion_reason": doc.exclusion_reason,
                    },
                )
            )

    def list_source_documents(self, project_id: str) -> List[SourceDocument]:
        rows = self._conn.execute(
            "SELECT * FROM source_documents WHERE project_id = ? ORDER BY ingested_at, id",
            (project_id,),
        ).fetchall()
        return [SourceDocument(**dict(r)) for r in rows]

    def save_classification(self, classification: VentureClassification) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO classifications (project_id, payload_json, created_at)
                VALUES (?, ?, ?)
                """,
                (
                    classification.project_id,
                    classification.model_dump_json(),
                    classification.classified_at,
                ),
            )
            self.append_event(
                EventRecord(
                    project_id=classification.project_id,
                    actor=classification.override_actor or "classifier",
                    action="VENTURE_CLASSIFIED",
                    payload=classification.model_dump(),
                )
            )

    def get_latest_classification(
        self, project_id: str
    ) -> Optional[VentureClassification]:
        row = self._conn.execute(
            """
            SELECT payload_json FROM classifications
            WHERE project_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (project_id,),
        ).fetchone()
        return VentureClassification.model_validate_json(row["payload_json"]) if row else None

    def save_manifest(
        self,
        project_id: str,
        items: List[ManifestItem],
        registry_version: str,
        reason: str = "INITIAL_INSTANTIATION",
    ) -> int:
        now = utc_now_iso()
        with self._conn:
            row = self._conn.execute(
                "SELECT manifest_version FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            if not row:
                raise ValueError(f"Project not found: {project_id}")
            new_version = int(row["manifest_version"]) + 1

            for item in items:
                self._conn.execute(
                    """
                    INSERT INTO manifest_items (
                        project_id, manifest_version, document_id, applicability, reason,
                        override_actor, status, evidence_maturity, owner_role,
                        artifact_version, qa_verdict, approval_status,
                        is_canonical_required, last_updated
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        new_version,
                        item.document_id,
                        item.applicability.value,
                        item.reason,
                        item.override_actor,
                        item.status.value,
                        item.evidence_maturity.value,
                        item.owner_role,
                        item.artifact_version,
                        item.qa_verdict.value,
                        item.approval_status,
                        1 if item.is_canonical_required else 0,
                        now,
                    ),
                )

            self._conn.execute(
                """
                UPDATE projects
                SET manifest_version = ?, registry_version = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_version, registry_version, now, project_id),
            )
            self.append_event(
                EventRecord(
                    project_id=project_id,
                    actor="registry_engine",
                    action="MANIFEST_SAVED",
                    payload={
                        "manifest_version": new_version,
                        "item_count": len(items),
                        "reason": reason,
                    },
                )
            )
            return new_version

    def get_manifest(
        self, project_id: str, manifest_version: Optional[int] = None
    ) -> List[ManifestItem]:
        if manifest_version is None:
            proj = self.get_project(project_id)
            if not proj:
                return []
            manifest_version = int(proj["manifest_version"])
        rows = self._conn.execute(
            """
            SELECT * FROM manifest_items
            WHERE project_id = ? AND manifest_version = ?
            ORDER BY document_id
            """,
            (project_id, manifest_version),
        ).fetchall()
        proj = self.get_project(project_id)
        reg_ver = proj["registry_version"] if proj else ""
        return [
            ManifestItem(
                project_id=r["project_id"],
                document_id=r["document_id"],
                definition_version=reg_ver or "",
                phase="",
                applicability=r["applicability"],
                reason=r["reason"],
                override_actor=r["override_actor"],
                status=r["status"],
                evidence_maturity=r["evidence_maturity"],
                owner_role=r["owner_role"],
                artifact_version=r["artifact_version"],
                qa_verdict=r["qa_verdict"],
                approval_status=r["approval_status"],
                is_canonical_required=bool(r["is_canonical_required"]),
                last_updated=r["last_updated"],
            )
            for r in rows
        ]

    def save_citation(self, project_id: str, citation: CitationRecord) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO citations (citation_id, project_id, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (citation.citation_id, project_id, citation.model_dump_json(), utc_now_iso()),
            )
            self.append_event(
                EventRecord(
                    project_id=project_id,
                    actor="researcher",
                    action="CITATION_APPENDED",
                    payload={"citation_id": citation.citation_id, "claim_id": citation.claim_id},
                )
            )

    def save_decision(self, decision: DecisionRecord) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO decisions (dec_id, project_id, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (decision.dec_id, decision.project_id, decision.model_dump_json(), decision.date),
            )
            self.append_event(
                EventRecord(
                    project_id=decision.project_id,
                    actor=decision.owner,
                    action="DECISION_APPENDED",
                    payload={"dec_id": decision.dec_id, "status": decision.status},
                )
            )

    def save_qa_verdict(self, result: ScopeGateResult) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO qa_verdicts
                (project_id, manifest_version, deterministic_status, critic_interface_status, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    result.project_id,
                    result.manifest_version,
                    result.deterministic_status.value,
                    result.critic_interface_status,
                    result.model_dump_json(),
                    result.checked_at,
                ),
            )
            self.append_event(
                EventRecord(
                    project_id=result.project_id,
                    actor="scope_gate",
                    action="SCOPE_QA_RECORDED",
                    payload={
                        "manifest_version": result.manifest_version,
                        "deterministic_status": result.deterministic_status.value,
                        "defect_count": len(result.defects),
                    },
                )
            )

    def list_events(self, project_id: str) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM events WHERE project_id = ? ORDER BY id", (project_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def save_citation_if_new(self, project_id: str, citation: CitationRecord) -> None:
        with self._conn:
            row = self._conn.execute(
                "SELECT 1 FROM citations WHERE project_id = ? AND citation_id = ?",
                (project_id, citation.citation_id),
            ).fetchone()
            if row is not None:
                return
            self._conn.execute(
                """
                INSERT INTO citations (citation_id, project_id, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (citation.citation_id, project_id, citation.model_dump_json(), utc_now_iso()),
            )
            self.append_event(
                EventRecord(
                    project_id=project_id,
                    actor="researcher",
                    action="CITATION_APPENDED",
                    payload={"citation_id": citation.citation_id, "claim_id": citation.claim_id},
                )
            )

    def save_task_execution(
        self,
        project_id: str,
        task: Dict[str, Any],
        result: Dict[str, Any],
        idempotency_key: str,
    ) -> None:
        now = utc_now_iso()
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO tasks (
                    idempotency_key, project_id, task_id, phase, role_key,
                    expert_id, skill_id, task_json, result_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    idempotency_key,
                    project_id,
                    task["task_id"],
                    task["phase"],
                    task["role_key"],
                    task["expert_id"],
                    task.get("skill_id"),
                    json.dumps(task, sort_keys=True, default=str),
                    json.dumps(result, sort_keys=True, default=str),
                    now,
                ),
            )
            self.append_event(
                EventRecord(
                    project_id=project_id,
                    actor=task["role_key"],
                    action="TASK_EXECUTED",
                    payload={
                        "task_id": task["task_id"],
                        "expert_id": task["expert_id"],
                        "skill_id": task.get("skill_id"),
                        "skill_version": result.get("skill_version", "1.0.0"),
                        "runtime_mode": result.get("runtime_mode", "LOCAL_DETERMINISTIC"),
                        "status": result.get("status"),
                        "idempotency_key": idempotency_key,
                    },
                )
            )

    def get_task_result_by_idempotency_key(
        self, project_id: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        row = self._conn.execute(
            """
            SELECT result_json FROM tasks
            WHERE project_id = ? AND idempotency_key = ?
            """,
            (project_id, idempotency_key),
        ).fetchone()
        return json.loads(row["result_json"]) if row else None

    def save_artifact_idempotent(
        self,
        project_id: str,
        phase: str,
        artifact_path: str,
        content: str,
        qa_status: str,
    ) -> str:
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        now = utc_now_iso()
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO artifacts
                (project_id, phase, artifact_path, sha256, content, qa_status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (project_id, phase, artifact_path, digest, content, qa_status, now),
            )
            self.append_event(
                EventRecord(
                    project_id=project_id,
                    actor="workflow_engine",
                    action="ARTIFACT_STORED",
                    payload={
                        "phase": phase,
                        "artifact_path": artifact_path,
                        "sha256": digest,
                        "qa_status": qa_status,
                    },
                )
            )
        return digest

    def list_artifacts(self, project_id: str, phase: Optional[str] = None) -> List[Dict[str, Any]]:
        if phase:
            rows = self._conn.execute(
                "SELECT * FROM artifacts WHERE project_id = ? AND phase = ? ORDER BY artifact_path",
                (project_id, phase),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM artifacts WHERE project_id = ? ORDER BY phase, artifact_path",
                (project_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def export_citations_jsonl(self, project_id: str, out_path: str | Path) -> int:
        rows = self._conn.execute(
            "SELECT payload_json FROM citations WHERE project_id = ? ORDER BY citation_id",
            (project_id,),
        ).fetchall()
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [r["payload_json"] for r in rows]
        target.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return len(lines)

    def export_decisions_jsonl(self, project_id: str, out_path: str | Path) -> int:
        rows = self._conn.execute(
            "SELECT payload_json FROM decisions WHERE project_id = ? ORDER BY dec_id",
            (project_id,),
        ).fetchall()
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [r["payload_json"] for r in rows]
        target.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return len(lines)
