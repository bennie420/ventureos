"""Deterministic local source ingestion and venture classification (no cloud API calls)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import List, Optional, Tuple

from ventureos.schemas.models import SourceDocument, VentureClassification

SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf", ".json", ".csv"}

KEYWORD_FLAG_MAP = {
    "xr": ("xr", ["xr", "extended reality", "spatial computing"]),
    "ar": ("ar", ["ar", "augmented reality"]),
    "vr": ("vr", ["vr", "virtual reality"]),
    "mr": ("mr", ["mr", "mixed reality"]),
    "retail": ("partners", ["retail", "endcap", "store", "merchandising"]),
    "integrations": ("integrations", ["integration", "inventory", "cart", "pos", "shopify"]),
    "software": ("software", ["software", "app", "platform", "api"]),
    "ai": ("ai", ["ai", "machine learning", "llm", "model"]),
    "regulated_data": (
        "regulated_data",
        ["hipaa", "phi", "pii", "gdpr", "ccpa", "regulated data", "biometric"],
    ),
    "personal_data": ("personal_data", ["personal data", "user profile", "tracking"]),
    "pilot": ("pilot_planned", ["pilot", "trial", "poc"]),
    "revenue": ("revenue_model", ["pricing", "subscription", "saas", "revenue"]),
    "fundraising": ("equity_funding", ["seed", "investor", "fundrais", "vc"]),
    "grant": ("grant_seeking", ["grant", "sbir", "sttr", "nonprofit"]),
}


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def ingest_files(
    project_id: str,
    paths: List[str | Path],
    unrelated_markers: Tuple[str, ...] = ("unrelated", "recipe", "vacation", "personal_notes"),
) -> List[SourceDocument]:
    """Ingest local files with SHA-256 hash and explicit exclusion reasons for unrelated files."""
    docs: List[SourceDocument] = []
    for idx, raw_path in enumerate(paths, start=1):
        p = Path(raw_path).resolve()
        if not p.is_file():
            docs.append(
                SourceDocument(
                    id=f"SRC-{idx:03d}",
                    project_id=project_id,
                    filename=p.name,
                    path=str(p),
                    sha256="",
                    size_bytes=0,
                    extraction_status="ERROR",
                    exclusion_reason="File not found on disk.",
                )
            )
            continue

        digest = compute_sha256(p)
        size = p.stat().st_size
        lower_name = p.name.lower()

        if p.suffix.lower() not in SUPPORTED_EXTENSIONS:
            status = "EXCLUDED"
            reason = f"Unsupported file extension '{p.suffix}'."
        elif any(marker in lower_name for marker in unrelated_markers):
            status = "EXCLUDED"
            reason = f"Flagged as unrelated to venture scope based on filename '{p.name}'."
        else:
            status = "INGESTED"
            reason = None

        docs.append(
            SourceDocument(
                id=f"SRC-{idx:03d}",
                project_id=project_id,
                filename=p.name,
                path=str(p),
                sha256=digest,
                size_bytes=size,
                extraction_status=status,
                exclusion_reason=reason,
            )
        )
    return docs


def classify_venture(
    project_id: str,
    source_docs: List[SourceDocument],
    override_types: Optional[List[str]] = None,
    override_flags: Optional[List[str]] = None,
    override_risk_flags: Optional[List[str]] = None,
    override_actor: Optional[str] = None,
) -> VentureClassification:
    """Deterministic keyword-based local classifier with founder override support."""
    corpus_parts: List[str] = []
    for doc in source_docs:
        if doc.extraction_status != "INGESTED":
            continue
        p = Path(doc.path)
        if p.suffix.lower() in {".md", ".txt", ".json", ".csv"} and p.is_file():
            corpus_parts.append(p.read_text(encoding="utf-8", errors="ignore").lower())
        else:
            corpus_parts.append(doc.filename.lower())
    corpus = "\n".join(corpus_parts)

    detected_flags: List[str] = []
    detected_risk_flags: List[str] = []
    venture_types: List[str] = []

    for key, (flag, terms) in KEYWORD_FLAG_MAP.items():
        if any(term in corpus for term in terms):
            if flag not in detected_flags:
                detected_flags.append(flag)
            if flag == "regulated_data" and flag not in detected_risk_flags:
                detected_risk_flags.append(flag)

    if any(f in detected_flags for f in ("xr", "ar", "vr", "mr")):
        venture_types.append("xr")
    if "partners" in detected_flags and "revenue_model" in detected_flags:
        venture_types.append("b2b2c")
    if "software" in detected_flags:
        venture_types.append("software")
    if not venture_types:
        venture_types.append("general_venture")

    confidence = min(0.95, 0.35 + 0.1 * len(detected_flags))
    has_override = bool(override_types or override_flags or override_risk_flags)

    final_types = override_types if override_types is not None else venture_types
    final_flags = sorted(set(detected_flags).union(override_flags or []))
    final_risk_flags = sorted(set(detected_risk_flags).union(override_risk_flags or []))

    rationale = (
        f"Local deterministic classification matched {len(detected_flags)} flag(s)"
        + (" with founder override applied." if has_override else ".")
    )

    return VentureClassification(
        project_id=project_id,
        venture_types=final_types,
        flags=final_flags,
        risk_flags=final_risk_flags,
        confidence=round(confidence, 2),
        founder_override=has_override,
        override_actor=override_actor if has_override else None,
        rationale=rationale,
    )
