"""Retired legacy ADK pipeline shim — delegates to native ADK 2.17.1 Workflow.

All legacy template workflow orchestration has been retired in M004-R.
Import `build_ventureos_app` and `build_ventureos_workflow` directly from
`ventureos.adk_workflow` for new code.

Nothing is instantiated at module import time.
"""

from __future__ import annotations

from ventureos.adk_workflow import (
    DEFAULT_APP_NAME,
    build_ventureos_app,
    build_ventureos_workflow,
)

__all__ = [
    "DEFAULT_APP_NAME",
    "build_ventureos_app",
    "build_ventureos_workflow",
]
