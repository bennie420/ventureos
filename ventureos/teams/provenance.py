"""Source verification & claim-to-passage provenance for curated research bundles."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, Iterable, List, Optional, Set

from pydantic import BaseModel, Field


def sha256_text(text: str) -> str:
    """Return canonical lowercase SHA-256 hex digest of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class CuratedSource(BaseModel):
    source_id: str
    title: str
    content: str
    source_sha256: Optional[str] = None

    def content_sha256(self) -> str:
        """Compute SHA-256 of the source's full content."""
        return sha256_text(self.content)


class PassageBinding(BaseModel):
    claim_id: str
    source_id: str
    start_offset: int
    end_offset: int
    verbatim_quote: str
    passage_sha256: str
    citation_id: Optional[str] = None
    source_sha256: Optional[str] = None


class CitationVerificationResult(BaseModel):
    ok: bool
    verified_citation_ids: List[str] = Field(default_factory=list)
    rejected_citation_ids: List[str] = Field(default_factory=list)
    defects: List[str] = Field(default_factory=list)


def bind_claim_to_passage(
    claim_id: str,
    source: CuratedSource,
    quote: str,
    *,
    citation_id: Optional[str] = None,
) -> PassageBinding:
    """Bind a claim to an exact verbatim passage inside a curated source."""
    if not quote:
        raise ValueError(f"Empty quote cannot bind claim '{claim_id}'.")
    idx = source.content.find(quote)
    if idx < 0:
        raise ValueError(
            f"Quote for claim '{claim_id}' not found verbatim in source '{source.source_id}'."
        )
    end = idx + len(quote)
    digest = sha256_text(quote)
    src_digest = source.content_sha256()
    if source.source_sha256 is not None and source.source_sha256 != src_digest:
        raise ValueError(
            f"CuratedSource '{source.source_id}' source_sha256 mismatch against content."
        )
    return PassageBinding(
        claim_id=claim_id,
        source_id=source.source_id,
        start_offset=idx,
        end_offset=end,
        verbatim_quote=quote,
        passage_sha256=digest,
        citation_id=citation_id,
        source_sha256=src_digest,
    )


def verify_passage_binding(
    binding: PassageBinding,
    sources_by_id: Dict[str, CuratedSource],
) -> bool:
    """Independently verify that a claim's bound passage matches source content and SHA-256."""
    src = sources_by_id.get(binding.source_id)
    if src is None:
        return False
    if (
        binding.start_offset < 0
        or binding.end_offset < binding.start_offset
        or binding.end_offset > len(src.content)
    ):
        return False
    actual_src_sha = src.content_sha256()
    if src.source_sha256 is not None and src.source_sha256 != actual_src_sha:
        return False
    if binding.source_sha256 is not None and binding.source_sha256 != actual_src_sha:
        return False
    slice_text = src.content[binding.start_offset : binding.end_offset]
    if slice_text != binding.verbatim_quote:
        return False
    return sha256_text(slice_text) == binding.passage_sha256


def verify_all_bindings(
    bindings: List[PassageBinding],
    sources_by_id: Dict[str, CuratedSource],
) -> List[str]:
    """Return list of claim_ids whose passage binding failed verification."""
    return [b.claim_id for b in bindings if not verify_passage_binding(b, sources_by_id)]


def _field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def verify_citations_against_sources(
    citations: Iterable[Any],
    bindings: List[PassageBinding],
    sources_by_id: Dict[str, CuratedSource],
    *,
    known_citation_ids: Optional[Set[str]] = None,
    known_source_sha256s: Optional[Set[str]] = None,
) -> CitationVerificationResult:
    """Reject fabricated citation_ids, unknown sources, or mismatched source_sha256/offsets."""
    verified_ids: List[str] = []
    rejected_ids: List[str] = []
    defects: List[str] = []

    bindings_by_cit: Dict[str, List[PassageBinding]] = {}
    bindings_by_claim: Dict[str, List[PassageBinding]] = {}
    for b in bindings:
        if not verify_passage_binding(b, sources_by_id):
            defects.append(
                f"INVALID_BINDING: claim '{b.claim_id}' source '{b.source_id}' "
                f"failed offset/quote/SHA-256 verification."
            )
            if b.citation_id and b.citation_id not in rejected_ids:
                rejected_ids.append(b.citation_id)
            continue
        if known_source_sha256s is not None:
            src_sha = b.source_sha256 or sources_by_id[b.source_id].content_sha256()
            if src_sha not in known_source_sha256s:
                defects.append(
                    f"UNKNOWN_SOURCE_SHA256: binding for claim '{b.claim_id}' references "
                    f"unregistered source hash '{src_sha}'."
                )
                if b.citation_id and b.citation_id not in rejected_ids:
                    rejected_ids.append(b.citation_id)
                continue
        if b.citation_id:
            bindings_by_cit.setdefault(b.citation_id, []).append(b)
        bindings_by_claim.setdefault(b.claim_id, []).append(b)

    seen_cit_fingerprints: Dict[str, tuple[Optional[str], Optional[str], Optional[str]]] = {}
    for cit in citations:
        cit_id = _field(cit, "citation_id")
        claim_id = _field(cit, "claim_id")
        source_id = _field(cit, "source_id")
        source_sha = _field(cit, "source_sha256")
        url_or_ref = _field(cit, "url_or_ref")

        if not cit_id or not isinstance(cit_id, str):
            defects.append(f"MISSING_CITATION_ID: citation for claim '{claim_id}' lacks citation_id.")
            continue

        fingerprint = (claim_id, source_id, url_or_ref)
        prev = seen_cit_fingerprints.get(cit_id)
        if prev is not None and prev != fingerprint:
            defects.append(
                f"CONFLICTING_CITATION_ID: '{cit_id}' reused with conflicting metadata."
            )
            if cit_id not in rejected_ids:
                rejected_ids.append(cit_id)
            continue
        seen_cit_fingerprints[cit_id] = fingerprint

        cit_ok = True
        if known_citation_ids is not None and cit_id not in known_citation_ids:
            defects.append(
                f"FABRICATED_CITATION: citation_id '{cit_id}' not found in verified/known set."
            )
            cit_ok = False

        if source_id is not None:
            src = sources_by_id.get(source_id)
            if src is None:
                defects.append(
                    f"UNKNOWN_SOURCE: citation '{cit_id}' references unknown source_id '{source_id}'."
                )
                cit_ok = False
            else:
                actual_sha = src.content_sha256()
                if source_sha is not None and source_sha != actual_sha:
                    defects.append(
                        f"SOURCE_SHA256_MISMATCH: citation '{cit_id}' hash '{source_sha}' "
                        f"!= source '{source_id}' hash '{actual_sha}'."
                    )
                    cit_ok = False
                if known_source_sha256s is not None and actual_sha not in known_source_sha256s:
                    defects.append(
                        f"UNKNOWN_SOURCE_SHA256: citation '{cit_id}' source hash '{actual_sha}' "
                        f"not in known_source_sha256s."
                    )
                    cit_ok = False
        elif source_sha is not None and known_source_sha256s is not None:
            if source_sha not in known_source_sha256s:
                defects.append(
                    f"UNKNOWN_SOURCE_SHA256: citation '{cit_id}' hash '{source_sha}' "
                    f"not in known_source_sha256s."
                )
                cit_ok = False

        # If caller supplied bindings, require any matching binding to be valid.
        matching_bindings = bindings_by_cit.get(cit_id) or (
            bindings_by_claim.get(claim_id, []) if claim_id else []
        )
        if cit_id in rejected_ids:
            cit_ok = False
        elif bindings and not matching_bindings:
            # Verify claim wasn't tied to an invalid binding only (already recorded above).
            has_invalid_for_cit = any(
                (b.citation_id == cit_id or (claim_id and b.claim_id == claim_id))
                and not verify_passage_binding(b, sources_by_id)
                for b in bindings
            )
            if has_invalid_for_cit:
                cit_ok = False

        if cit_ok:
            if cit_id not in verified_ids:
                verified_ids.append(cit_id)
        elif cit_id not in rejected_ids:
            rejected_ids.append(cit_id)

    return CitationVerificationResult(
        ok=len(defects) == 0,
        verified_citation_ids=verified_ids,
        rejected_citation_ids=rejected_ids,
        defects=defects,
    )
