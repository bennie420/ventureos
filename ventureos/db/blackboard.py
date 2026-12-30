"""Transactional, thread-safe SQLite (WAL) Blackboard for VentureOS."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from ventureos.schemas.models import (
    AssumptionRecord,
    BudgetLedgerRecord,
    CanonicalArtifactContract,
    CheckpointRecord,
    CitationRecord,
    ClaimRecord,
    DecisionRecord,
    EventRecord,
    EvidenceClassification,
    LockedFactRecord,
    ManifestItem,
    MasterDocumentRegistry,
    ScopeGateResult,
    SourceDocument,
    VentureClassification,
    utc_now_iso,
)


class ConcurrencyError(RuntimeError):
    """Raised on optimistic concurrency conflict (e.g. manifest_version mismatch)."""


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;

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
    id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    extraction_status TEXT NOT NULL,
    exclusion_reason TEXT,
    ingested_at TEXT NOT NULL,
    PRIMARY KEY (project_id, id),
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
    phase TEXT NOT NULL DEFAULT '',
    definition_version TEXT NOT NULL DEFAULT '',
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
    artifact_sha256 TEXT,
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

CREATE TRIGGER IF NOT EXISTS trg_events_no_update
BEFORE UPDATE ON events
BEGIN
    SELECT RAISE(ABORT, 'events table is append-only');
END;

CREATE TRIGGER IF NOT EXISTS trg_events_no_delete
BEFORE DELETE ON events
BEGIN
    SELECT RAISE(ABORT, 'events table is append-only');
END;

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

CREATE TABLE IF NOT EXISTS claims (
    project_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    phase TEXT NOT NULL,
    text TEXT NOT NULL,
    classification TEXT NOT NULL,
    source_ref TEXT,
    citation_id TEXT,
    passage_sha256 TEXT,
    is_quantitative INTEGER NOT NULL DEFAULT 0,
    conflicts_with_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, claim_id),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS assumptions (
    project_id TEXT NOT NULL,
    assumption_id TEXT NOT NULL,
    statement TEXT NOT NULL,
    basis TEXT NOT NULL DEFAULT '',
    impact TEXT NOT NULL DEFAULT 'MEDIUM',
    validation_method TEXT NOT NULL DEFAULT '',
    owner TEXT NOT NULL DEFAULT 'researcher',
    status TEXT NOT NULL DEFAULT 'OPEN',
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, assumption_id),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS locked_facts (
    project_id TEXT NOT NULL,
    fact_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    locked_at TEXT NOT NULL,
    PRIMARY KEY (project_id, fact_id, version),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS checkpoints (
    project_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    invocation_id TEXT NOT NULL,
    node_name TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    status TEXT NOT NULL,
    artifact_sha256 TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, session_id, node_name, attempt),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS budget_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    team_name TEXT NOT NULL,
    role_key TEXT NOT NULL,
    invocation_id TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    total_tokens INTEGER NOT NULL,
    estimated_cost_usd REAL NOT NULL,
    latency_ms REAL NOT NULL,
    model_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (project_id, idempotency_key),
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
"""


def _payload_hash(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class BlackboardDB:
    """Thread-safe SQLite (WAL) Blackboard with atomic BEGIN IMMEDIATE writes and append-only event log."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._tx_depth = 0
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            timeout=5.0,
            isolation_level=None,
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode = WAL;")
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA busy_timeout = 5000;")
            self._conn.executescript(SCHEMA_SQL)
            self._apply_migrations()
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA busy_timeout = 5000;")

    def _table_columns(self, table_name: str) -> List[sqlite3.Row]:
        return self._conn.execute(f"PRAGMA table_info({table_name})").fetchall()

    def _apply_migrations(self) -> None:
        # 1. manifest_items: add phase and definition_version columns if missing
        manifest_cols = {r["name"] for r in self._table_columns("manifest_items")}
        if "phase" not in manifest_cols:
            self._conn.execute(
                "ALTER TABLE manifest_items ADD COLUMN phase TEXT NOT NULL DEFAULT ''"
            )
        if "definition_version" not in manifest_cols:
            self._conn.execute(
                "ALTER TABLE manifest_items ADD COLUMN definition_version TEXT NOT NULL DEFAULT ''"
            )

        # 2. qa_verdicts: add artifact_sha256 column if missing
        qa_cols = {r["name"] for r in self._table_columns("qa_verdicts")}
        if "artifact_sha256" not in qa_cols:
            self._conn.execute("ALTER TABLE qa_verdicts ADD COLUMN artifact_sha256 TEXT")

        # 3. source_documents: migrate legacy single-column PK (id) to (project_id, id)
        src_cols = self._table_columns("source_documents")
        pk_cols = [
            r["name"]
            for r in sorted((r for r in src_cols if int(r["pk"]) > 0), key=lambda r: int(r["pk"]))
        ]
        if pk_cols != ["project_id", "id"]:
            with self._write_tx() as conn:
                conn.execute(
                    """
                    CREATE TABLE source_documents_new (
                        id TEXT NOT NULL,
                        project_id TEXT NOT NULL,
                        filename TEXT NOT NULL,
                        path TEXT NOT NULL,
                        sha256 TEXT NOT NULL,
                        size_bytes INTEGER NOT NULL,
                        extraction_status TEXT NOT NULL,
                        exclusion_reason TEXT,
                        ingested_at TEXT NOT NULL,
                        PRIMARY KEY (project_id, id),
                        FOREIGN KEY (project_id) REFERENCES projects(id)
                    )
                    """
                )
                conn.execute(
                    """
                    INSERT INTO source_documents_new
                    (id, project_id, filename, path, sha256, size_bytes, extraction_status, exclusion_reason, ingested_at)
                    SELECT id, project_id, filename, path, sha256, size_bytes, extraction_status, exclusion_reason, ingested_at
                    FROM source_documents
                    """
                )
                conn.execute("DROP TABLE source_documents")
                conn.execute("ALTER TABLE source_documents_new RENAME TO source_documents")

    @contextmanager
    def _write_tx(self) -> Iterator[sqlite3.Connection]:
        """Serialize writes via RLock + explicit BEGIN IMMEDIATE (with savepoints for nested calls)."""
        with self._lock:
            depth = self._tx_depth
            sp_name = f"vos_sp_{depth}"
            if depth == 0:
                self._conn.execute("BEGIN IMMEDIATE")
            else:
                self._conn.execute(f"SAVEPOINT {sp_name}")
            self._tx_depth = depth + 1
            try:
                yield self._conn
            except BaseException:
                self._tx_depth = depth
                if depth == 0:
                    if self._conn.in_transaction:
                        self._conn.execute("ROLLBACK")
                else:
                    if self._conn.in_transaction:
                        self._conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
                        self._conn.execute(f"RELEASE SAVEPOINT {sp_name}")
                raise
            else:
                self._tx_depth = depth
                if depth == 0:
                    self._conn.execute("COMMIT")
                else:
                    self._conn.execute(f"RELEASE SAVEPOINT {sp_name}")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "BlackboardDB":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def append_event(self, event: EventRecord) -> None:
        payload_json = json.dumps(event.payload, sort_keys=True, default=str)
        payload_hash = _payload_hash(event.payload)
        with self._write_tx() as conn:
            conn.execute(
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
                    payload_hash,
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
        with self._write_tx() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO projects
                (id, name, manifest_version, phase, status, registry_version, contract_source, created_at, updated_at)
                VALUES (?, ?, 0, 'phase_0', 'INITIALIZED', ?, ?, ?, ?)
                """,
                (project_id, name, registry_version, contract_source, now, now),
            )
            if cur.rowcount == 1:
                self.append_event(
                    EventRecord(
                        project_id=project_id,
                        actor="system",
                        action="PROJECT_CREATED",
                        payload={"name": name, "registry_version": registry_version},
                    )
                )

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            return dict(row) if row else None

    def store_registry(self, registry: MasterDocumentRegistry) -> None:
        with self._write_tx() as conn:
            for defn in registry.definitions:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO registry_definitions
                    (registry_version, document_id, payload_json)
                    VALUES (?, ?, ?)
                    """,
                    (registry.version, defn.id, defn.model_dump_json()),
                )

    def store_canonical_contract(self, contract: CanonicalArtifactContract) -> None:
        with self._write_tx() as conn:
            for art in contract.artifacts:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO canonical_artifacts
                    (source_skill, canonical_path, payload_json)
                    VALUES (?, ?, ?)
                    """,
                    (contract.source_skill, art.canonical_path, art.model_dump_json()),
                )

    def save_source_document(self, doc: SourceDocument) -> None:
        with self._write_tx() as conn:
            conn.execute(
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
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM source_documents WHERE project_id = ? ORDER BY ingested_at, id",
                (project_id,),
            ).fetchall()
            return [SourceDocument(**dict(r)) for r in rows]

    def save_classification(self, classification: VentureClassification) -> None:
        with self._write_tx() as conn:
            conn.execute(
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
        with self._lock:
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
        expected_version: Optional[int] = None,
    ) -> int:
        now = utc_now_iso()
        with self._write_tx() as conn:
            row = conn.execute(
                "SELECT manifest_version FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            if not row:
                raise ValueError(f"Project not found: {project_id}")
            current_version = int(row["manifest_version"])
            if expected_version is not None and current_version != expected_version:
                raise ConcurrencyError(
                    f"Manifest version conflict for '{project_id}': "
                    f"expected {expected_version}, actual {current_version}."
                )
            new_version = current_version + 1

            for item in items:
                conn.execute(
                    """
                    INSERT INTO manifest_items (
                        project_id, manifest_version, document_id, phase, definition_version,
                        applicability, reason, override_actor, status, evidence_maturity,
                        owner_role, artifact_version, qa_verdict, approval_status,
                        is_canonical_required, last_updated
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        new_version,
                        item.document_id,
                        item.phase or "",
                        item.definition_version or registry_version,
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

            conn.execute(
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
        with self._lock:
            proj = self.get_project(project_id)
            if not proj:
                return []
            if manifest_version is None:
                manifest_version = int(proj["manifest_version"])
            rows = self._conn.execute(
                """
                SELECT * FROM manifest_items
                WHERE project_id = ? AND manifest_version = ?
                ORDER BY document_id
                """,
                (project_id, manifest_version),
            ).fetchall()
            reg_ver = proj["registry_version"] or ""
            return [
                ManifestItem(
                    project_id=r["project_id"],
                    document_id=r["document_id"],
                    definition_version=r["definition_version"] or reg_ver,
                    phase=r["phase"] or "",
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
        with self._write_tx() as conn:
            conn.execute(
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

    def save_citation_if_new(self, project_id: str, citation: CitationRecord) -> None:
        with self._write_tx() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO citations (citation_id, project_id, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (citation.citation_id, project_id, citation.model_dump_json(), utc_now_iso()),
            )
            if cur.rowcount == 1:
                self.append_event(
                    EventRecord(
                        project_id=project_id,
                        actor="researcher",
                        action="CITATION_APPENDED",
                        payload={"citation_id": citation.citation_id, "claim_id": citation.claim_id},
                    )
                )

    def list_citations(self, project_id: str) -> List[CitationRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT payload_json FROM citations WHERE project_id = ? ORDER BY citation_id",
                (project_id,),
            ).fetchall()
            return [CitationRecord.model_validate_json(r["payload_json"]) for r in rows]

    def save_decision(self, decision: DecisionRecord) -> None:
        with self._write_tx() as conn:
            conn.execute(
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

    def list_decisions(self, project_id: str) -> List[DecisionRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT payload_json FROM decisions WHERE project_id = ? ORDER BY dec_id",
                (project_id,),
            ).fetchall()
            return [DecisionRecord.model_validate_json(r["payload_json"]) for r in rows]

    def save_qa_verdict(self, result: ScopeGateResult) -> None:
        with self._write_tx() as conn:
            conn.execute(
                """
                INSERT INTO qa_verdicts
                (project_id, manifest_version, deterministic_status, critic_interface_status, artifact_sha256, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.project_id,
                    result.manifest_version,
                    result.deterministic_status.value,
                    result.critic_interface_status,
                    result.artifact_sha256,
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
                        "artifact_sha256": result.artifact_sha256,
                        "defect_count": len(result.defects),
                    },
                )
            )

    def list_qa_verdicts(
        self, project_id: str, manifest_version: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        with self._lock:
            if manifest_version is not None:
                rows = self._conn.execute(
                    """
                    SELECT * FROM qa_verdicts
                    WHERE project_id = ? AND manifest_version = ?
                    ORDER BY id
                    """,
                    (project_id, manifest_version),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM qa_verdicts WHERE project_id = ? ORDER BY id",
                    (project_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def list_events(self, project_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE project_id = ? ORDER BY id", (project_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    def save_task_execution(
        self,
        project_id: str,
        task: Dict[str, Any],
        result: Dict[str, Any],
        idempotency_key: str,
    ) -> None:
        now = utc_now_iso()
        with self._write_tx() as conn:
            cur = conn.execute(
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
            if cur.rowcount == 1:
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
        with self._lock:
            row = self._conn.execute(
                """
                SELECT result_json FROM tasks
                WHERE project_id = ? AND idempotency_key = ?
                """,
                (project_id, idempotency_key),
            ).fetchone()
            return json.loads(row["result_json"]) if row else None

    def list_tasks(
        self,
        project_id: str,
        phase: Optional[str] = None,
        role_key: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses = ["project_id = ?"]
        params: List[Any] = [project_id]
        if phase is not None:
            clauses.append("phase = ?")
            params.append(phase)
        if role_key is not None:
            clauses.append("role_key = ?")
            params.append(role_key)
        sql = f"SELECT * FROM tasks WHERE {' AND '.join(clauses)} ORDER BY created_at, task_id"
        with self._lock:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
            return [dict(r) for r in rows]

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
        with self._write_tx() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO artifacts
                (project_id, phase, artifact_path, sha256, content, qa_status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (project_id, phase, artifact_path, digest, content, qa_status, now),
            )
            if cur.rowcount == 1:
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

    def get_artifact(
        self, project_id: str, phase: str, artifact_path: str, sha256: str
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM artifacts
                WHERE project_id = ? AND phase = ? AND artifact_path = ? AND sha256 = ?
                """,
                (project_id, phase, artifact_path, sha256),
            ).fetchone()
            return dict(row) if row else None

    def get_latest_artifact(
        self, project_id: str, phase: str, artifact_path: str
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM artifacts
                WHERE project_id = ? AND phase = ? AND artifact_path = ?
                ORDER BY created_at DESC, rowid DESC LIMIT 1
                """,
                (project_id, phase, artifact_path),
            ).fetchone()
            return dict(row) if row else None

    def list_artifacts(self, project_id: str, phase: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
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

    # --- Claims ---

    def save_claim(self, claim: ClaimRecord) -> None:
        with self._write_tx() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO claims (
                    project_id, claim_id, phase, text, classification,
                    source_ref, citation_id, passage_sha256, is_quantitative,
                    conflicts_with_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim.project_id,
                    claim.claim_id,
                    claim.phase,
                    claim.text,
                    claim.classification.value,
                    claim.source_ref,
                    claim.citation_id,
                    claim.passage_sha256,
                    1 if claim.is_quantitative else 0,
                    json.dumps(claim.conflicts_with),
                    claim.created_at,
                ),
            )

    def list_claims(
        self, project_id: str, phase: Optional[str] = None
    ) -> List[ClaimRecord]:
        with self._lock:
            if phase is not None:
                rows = self._conn.execute(
                    "SELECT * FROM claims WHERE project_id = ? AND phase = ? ORDER BY claim_id",
                    (project_id, phase),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM claims WHERE project_id = ? ORDER BY claim_id",
                    (project_id,),
                ).fetchall()
            return [
                ClaimRecord(
                    project_id=r["project_id"],
                    claim_id=r["claim_id"],
                    phase=r["phase"],
                    text=r["text"],
                    classification=EvidenceClassification(r["classification"]),
                    source_ref=r["source_ref"],
                    citation_id=r["citation_id"],
                    passage_sha256=r["passage_sha256"],
                    is_quantitative=bool(r["is_quantitative"]),
                    conflicts_with=json.loads(r["conflicts_with_json"]),
                    created_at=r["created_at"],
                )
                for r in rows
            ]

    # --- Assumptions ---

    def save_assumption(self, assumption: AssumptionRecord) -> None:
        with self._write_tx() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO assumptions (
                    project_id, assumption_id, statement, basis, impact,
                    validation_method, owner, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    assumption.project_id,
                    assumption.assumption_id,
                    assumption.statement,
                    assumption.basis,
                    assumption.impact,
                    assumption.validation_method,
                    assumption.owner,
                    assumption.status,
                    assumption.created_at,
                ),
            )

    def list_assumptions(
        self, project_id: str, status: Optional[str] = None
    ) -> List[AssumptionRecord]:
        with self._lock:
            if status is not None:
                rows = self._conn.execute(
                    "SELECT * FROM assumptions WHERE project_id = ? AND status = ? ORDER BY assumption_id",
                    (project_id, status),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM assumptions WHERE project_id = ? ORDER BY assumption_id",
                    (project_id,),
                ).fetchall()
            return [AssumptionRecord(**dict(r)) for r in rows]

    # --- Locked Facts ---

    def save_locked_fact(self, fact: LockedFactRecord) -> str:
        payload_json = json.dumps(fact.payload, sort_keys=True, default=str)
        digest = fact.payload_sha256 or hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        with self._write_tx() as conn:
            existing = conn.execute(
                """
                SELECT payload_sha256 FROM locked_facts
                WHERE project_id = ? AND fact_id = ? AND version = ?
                """,
                (fact.project_id, fact.fact_id, fact.version),
            ).fetchone()
            if existing is not None:
                if existing["payload_sha256"] != digest:
                    raise ValueError(
                        f"Locked fact '{fact.fact_id}' v{fact.version} is immutable: "
                        f"existing sha256 {existing['payload_sha256']} != {digest}."
                    )
                return digest
            conn.execute(
                """
                INSERT INTO locked_facts (
                    project_id, fact_id, version, payload_json, payload_sha256, locked_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (fact.project_id, fact.fact_id, fact.version, payload_json, digest, fact.locked_at),
            )
        return digest

    def list_locked_facts(
        self, project_id: str, fact_id: Optional[str] = None
    ) -> List[LockedFactRecord]:
        with self._lock:
            if fact_id is not None:
                rows = self._conn.execute(
                    """
                    SELECT * FROM locked_facts
                    WHERE project_id = ? AND fact_id = ?
                    ORDER BY version
                    """,
                    (project_id, fact_id),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT * FROM locked_facts
                    WHERE project_id = ?
                    ORDER BY fact_id, version
                    """,
                    (project_id,),
                ).fetchall()
            return [
                LockedFactRecord(
                    project_id=r["project_id"],
                    fact_id=r["fact_id"],
                    version=int(r["version"]),
                    payload=json.loads(r["payload_json"]),
                    payload_sha256=r["payload_sha256"],
                    locked_at=r["locked_at"],
                )
                for r in rows
            ]

    # --- Checkpoints ---

    def save_checkpoint(self, checkpoint: CheckpointRecord) -> None:
        with self._write_tx() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO checkpoints (
                    project_id, session_id, invocation_id, node_name,
                    attempt, status, artifact_sha256, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    checkpoint.project_id,
                    checkpoint.session_id,
                    checkpoint.invocation_id,
                    checkpoint.node_name,
                    checkpoint.attempt,
                    checkpoint.status,
                    checkpoint.artifact_sha256,
                    checkpoint.created_at,
                ),
            )

    def list_checkpoints(
        self, project_id: str, session_id: Optional[str] = None
    ) -> List[CheckpointRecord]:
        with self._lock:
            if session_id is not None:
                rows = self._conn.execute(
                    """
                    SELECT * FROM checkpoints
                    WHERE project_id = ? AND session_id = ?
                    ORDER BY created_at, node_name, attempt
                    """,
                    (project_id, session_id),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT * FROM checkpoints
                    WHERE project_id = ?
                    ORDER BY created_at, session_id, node_name, attempt
                    """,
                    (project_id,),
                ).fetchall()
            return [CheckpointRecord(**dict(r)) for r in rows]

    def get_latest_checkpoint(
        self, project_id: str, session_id: Optional[str] = None
    ) -> Optional[CheckpointRecord]:
        with self._lock:
            if session_id is not None:
                row = self._conn.execute(
                    """
                    SELECT * FROM checkpoints
                    WHERE project_id = ? AND session_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT 1
                    """,
                    (project_id, session_id),
                ).fetchone()
            else:
                row = self._conn.execute(
                    """
                    SELECT * FROM checkpoints
                    WHERE project_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT 1
                    """,
                    (project_id,),
                ).fetchone()
            return CheckpointRecord(**dict(row)) if row else None

    # --- Budget Ledger ---

    def record_budget_usage(self, record: BudgetLedgerRecord) -> bool:
        """Idempotently persist a budget usage record. Returns True if inserted, False on replay."""
        with self._write_tx() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO budget_ledger (
                    project_id, team_name, role_key, invocation_id,
                    input_tokens, output_tokens, total_tokens,
                    estimated_cost_usd, latency_ms, model_id,
                    idempotency_key, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.project_id,
                    record.team_name,
                    record.role_key,
                    record.invocation_id,
                    record.input_tokens,
                    record.output_tokens,
                    record.total_tokens,
                    record.estimated_cost_usd,
                    record.latency_ms,
                    record.model_id,
                    record.idempotency_key,
                    record.created_at,
                ),
            )
            if cur.rowcount == 1:
                self.append_event(
                    EventRecord(
                        project_id=record.project_id,
                        actor=record.role_key,
                        action="BUDGET_USAGE_RECORDED",
                        payload={
                            "team_name": record.team_name,
                            "role_key": record.role_key,
                            "invocation_id": record.invocation_id,
                            "total_tokens": record.total_tokens,
                            "estimated_cost_usd": record.estimated_cost_usd,
                            "model_id": record.model_id,
                            "idempotency_key": record.idempotency_key,
                        },
                    )
                )
                return True
            return False

    def list_budget_usage(
        self, project_id: str, team_name: Optional[str] = None
    ) -> List[BudgetLedgerRecord]:
        with self._lock:
            if team_name is not None:
                rows = self._conn.execute(
                    """
                    SELECT * FROM budget_ledger
                    WHERE project_id = ? AND team_name = ?
                    ORDER BY id
                    """,
                    (project_id, team_name),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM budget_ledger WHERE project_id = ? ORDER BY id",
                    (project_id,),
                ).fetchall()
            return [BudgetLedgerRecord(**dict(r)) for r in rows]

    def get_budget_totals(self, project_id: str) -> Dict[str, Any]:
        with self._lock:
            global_row = self._conn.execute(
                """
                SELECT
                    COALESCE(SUM(total_tokens), 0) AS global_used,
                    COALESCE(SUM(estimated_cost_usd), 0.0) AS total_cost_usd,
                    COUNT(*) AS record_count
                FROM budget_ledger
                WHERE project_id = ?
                """,
                (project_id,),
            ).fetchone()
            team_rows = self._conn.execute(
                """
                SELECT team_name, COALESCE(SUM(total_tokens), 0) AS used
                FROM budget_ledger
                WHERE project_id = ?
                GROUP BY team_name
                """,
                (project_id,),
            ).fetchall()
            agent_rows = self._conn.execute(
                """
                SELECT role_key, COALESCE(SUM(total_tokens), 0) AS used
                FROM budget_ledger
                WHERE project_id = ?
                GROUP BY role_key
                """,
                (project_id,),
            ).fetchall()
            return {
                "global_used": int(global_row["global_used"]),
                "team_used": {r["team_name"]: int(r["used"]) for r in team_rows},
                "agent_used": {r["role_key"]: int(r["used"]) for r in agent_rows},
                "total_cost_usd": float(global_row["total_cost_usd"]),
                "record_count": int(global_row["record_count"]),
            }

    # --- Exports ---

    def export_citations_jsonl(self, project_id: str, out_path: str | Path) -> int:
        with self._lock:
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
        with self._lock:
            rows = self._conn.execute(
                "SELECT payload_json FROM decisions WHERE project_id = ? ORDER BY dec_id",
                (project_id,),
            ).fetchall()
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [r["payload_json"] for r in rows]
        target.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return len(lines)

    def export_assumptions_jsonl(self, project_id: str, out_path: str | Path) -> int:
        assumptions = self.list_assumptions(project_id)
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [a.model_dump_json() for a in assumptions]
        target.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return len(lines)
