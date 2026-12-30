"""Skill loader helper."""

from __future__ import annotations

from ventureos.skills.registry import SkillRegistry


def load_default_skill_registry() -> SkillRegistry:
    """Return the immutable default M002 Skill Registry."""
    return SkillRegistry()
