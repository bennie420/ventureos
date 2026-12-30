"""Source verification & claim-to-passage provenance for curated research bundles."""

from __future__ import annotations

import hashlib
from typing import Dict, List

from pydantic import BaseModel


class CuratedSource(BaseModel):
    source_id: str
    title: str
    content: str


class PassageBinding(BaseModel):
    claim_id: str
    source_id: str
    start_offset: int
    end_offset: int
    verbatim_quote: str
    passage_sha256: str


def bind_claim_to_passage(
    claim_id: str,
    source: CuratedSource,
    quote: str,
) -> PassageBinding:
    """Bind a claim to an exact verbatim passage inside a curated source."""
    idx = source.content.find(quote)
    if idx < 0:
        raise ValueError(
            f"Quote for claim '{claim_id}' not found verbatim in source '{source.source_id}'."
        )
    end = idx + len(quote)
    digest = hashlib.sha256(quote.encode("utf-8")).hexdigest()
    return PassageBinding(
        claim_id=claim_id,
        source_id=source.source_id,
        start_offset=idx,
        end_offset=end,
        verbatim_quote=quote,
        passage_sha256=digest,
    )


def verify_passage_binding(
    binding: PassageBinding,
    sources_by_id: Dict[str, CuratedSource],
) -> bool:
    """Independently verify that a claim's bound passage matches source content and SHA-256."""
    src = sources_by_id.get(binding.source_id)
    if src is None:
        return False
    slice_text = src.content[binding.start_offset : binding.end_offset]
    if slice_text != binding.verbatim_quote:
        return False
    return hashlib.sha256(slice_text.encode("utf-8")).hexdigest() == binding.passage_sha256


def verify_all_bindings(
    bindings: List[PassageBinding],
    sources_by_id: Dict[str, CuratedSource],
) -> List[str]:
    """Return list of claim_ids whose passage binding failed verification."""
    return [b.claim_id for b in bindings if not verify_passage_binding(b, sources_by_id)]
