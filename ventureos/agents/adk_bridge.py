"""Thin Google ADK 2.17.1 invocation bridge for VentureOS M004-R.

Replaces the retired disabled placeholder with a direct adapter that builds and
invokes the native ADK 2.17.1 Workflow via `ventureos.adk_workflow`.
Enforces `RuntimeMode` boundaries (cloud Gemini remains disabled unconditionally).
"""

from __future__ import annotations

from typing import Any, Callable, Optional, Tuple

from ventureos.adk_workflow import build_ventureos_app, build_ventureos_workflow
from ventureos.runtime_config import RuntimeMode


class ADKWorkflowBridge:
    """Thin bridge exposing native ADK 2.17.1 Workflow construction."""

    def __init__(
        self,
        runtime_mode: RuntimeMode | str = RuntimeMode.LOCAL_DETERMINISTIC,
    ) -> None:
        self.runtime_mode = (
            runtime_mode if isinstance(runtime_mode, RuntimeMode) else RuntimeMode(runtime_mode)
        )

    @staticmethod
    def is_adk_available() -> bool:
        try:
            import google.adk  # noqa: F401

            return True
        except ImportError:
            return False

    def build_app(
        self,
        *,
        db: Any,
        project_id: str,
        phase: str,
        session_service: Optional[Any] = None,
        llm_factory: Optional[Callable[..., Any]] = None,
        max_retries: int = 2,
        db_url: Optional[str] = None,
    ) -> Tuple[Any, Any]:
        """Build the resumable ADK 2.17.1 `App` and root `Workflow`."""
        return build_ventureos_app(
            db=db,
            project_id=project_id,
            phase=phase,
            session_service=session_service,
            runtime_mode=self.runtime_mode,
            llm_factory=llm_factory,
            max_retries=max_retries,
            db_url=db_url,
        )

    def build_workflow(
        self,
        *,
        db: Any,
        project_id: str,
        phase: str,
        llm_factory: Optional[Callable[..., Any]] = None,
        max_retries: int = 2,
    ) -> Any:
        """Build the native ADK 2.17.1 `Workflow` without wrapping in `App`."""
        return build_ventureos_workflow(
            db=db,
            project_id=project_id,
            phase=phase,
            runtime_mode=self.runtime_mode,
            llm_factory=llm_factory,
            max_retries=max_retries,
        )
