"""Shared context handed to every tool call.

Bundles the config, live task state, sandbox, and store so tools can enforce
grounding (recording reads, logging audit entries) without global state.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..config import AppConfig
from ..memory.store import MemoryStore
from ..orchestrator.state import TaskState
from .sandbox import Sandbox


@dataclass
class ToolContext:
    config: AppConfig
    state: TaskState
    sandbox: Sandbox
    store: MemoryStore
    role: str

    def audit(self, operation: str, path: str = "", detail: str = "", approved: bool = False) -> None:
        self.store.log_audit(
            task_id=self.state.task_id,
            agent=self.role,
            operation=operation,
            path=path,
            detail=detail,
            approved=approved,
        )
