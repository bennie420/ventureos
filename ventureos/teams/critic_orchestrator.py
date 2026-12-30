"""Tier 4 — Critic Orchestrator with independent context & defect routing (M004 v1.1)."""

from __future__ import annotations

from typing import Dict, List

from ventureos.teams.context_builder import RoleContext, build_role_context
from ventureos.teams.models import CriticRoutingOrder
from ventureos.teams.provenance import CuratedSource, PassageBinding, verify_all_bindings


class CriticOrchestrator:
    """Read-only independent Critic pulling context directly from Blackboard/sources."""

    tier = 4
    team_name = "critic"
    MAX_RETRIES = 2

    def build_independent_context(
        self,
        raw_sources: List[CuratedSource],
        token_limit: int = 2000,
    ) -> RoleContext:
        """Construct Critic context directly from curated sources, NOT Writer summaries (T-54)."""
        chunks = [f"[{s.source_id}] {s.title}: {s.content}" for s in raw_sources]
        return build_role_context(
            role_key="critic_orchestrator",
            instructions="Independently evaluate artifact accuracy against curated source passages.",
            untrusted_chunks=chunks,
            token_limit=token_limit,
        )

    def review(
        self,
        project_id: str,
        critic_task_id: str,
        target_team_planner: str,
        target_task_id: str,
        writer_summary: str,
        raw_sources: List[CuratedSource],
        bindings: List[PassageBinding],
        required_terms: List[str] | None = None,
        attempt_number: int = 1,
    ) -> CriticRoutingOrder:
        """Independently detect omissions and broken passage bindings."""
        defects: List[Dict[str, str]] = []
        sources_by_id = {s.source_id: s for s in raw_sources}

        # Check passage bindings directly against curated sources
        bad_claims = verify_all_bindings(bindings, sources_by_id)
        for cid in bad_claims:
            defects.append(
                {
                    "code": "INVALID_PASSAGE_BINDING",
                    "claim_id": cid,
                    "message": f"Claim '{cid}' passage binding failed SHA-256/verbatim check.",
                }
            )

        # Detect omissions present in independent context that Writer summary dropped
        for term in required_terms or []:
            if term not in writer_summary:
                defects.append(
                    {
                        "code": "OMISSION_DETECTED",
                        "term": term,
                        "message": f"Required evidence term '{term}' missing from Writer summary.",
                    }
                )

        return CriticRoutingOrder(
            project_id=project_id,
            critic_task_id=critic_task_id,
            target_team_planner=target_team_planner,
            target_task_id=target_task_id,
            defects=defects,
            attempt_number=attempt_number,
            max_retries=self.MAX_RETRIES,
        )
