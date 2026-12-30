"""Pydantic models for reusable Expert Skill definitions."""

from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field


class SkillDefinition(BaseModel):
    skill_id: str
    version: str = "1.0.0"
    purpose: str
    required_inputs: List[str] = Field(default_factory=list)
    structured_outputs: List[str] = Field(default_factory=list)
    prerequisites: List[str] = Field(default_factory=list)
    compatible_expert_roles: List[str] = Field(default_factory=list)
    evidence_requirements: List[str] = Field(default_factory=list)
    activation_phases: List[str] = Field(default_factory=list)
    mapped_document_ids: List[str] = Field(default_factory=list)
