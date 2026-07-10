"""Office runtime: shared services + per-role toolbox/agent factories.

One :class:`Office` instance is created per task. It owns the config, memory
store, LLM router, hook manager, and the live :class:`TaskState`, and builds a
role-scoped :class:`Toolbox` / :class:`Agent` on demand (each role only gets its
allowed tools).
"""

from __future__ import annotations

from typing import Dict

from ..agents.base import Agent, build_agent
from ..config import AppConfig
from ..hooks.manager import HookManager
from ..llm.router import LLMRouter
from ..memory.store import MemoryStore
from ..tools.toolbox import Toolbox
from .state import TaskState


class Office:
    def __init__(
        self,
        config: AppConfig,
        store: MemoryStore,
        router: LLMRouter,
        state: TaskState,
    ) -> None:
        self.config = config
        self.store = store
        self.router = router
        self.state = state
        self.hooks = HookManager(config)
        self._toolboxes: Dict[str, Toolbox] = {}
        self._agents: Dict[str, Agent] = {}

    def toolbox(self, role: str) -> Toolbox:
        if role not in self._toolboxes:
            self._toolboxes[role] = Toolbox(
                config=self.config,
                state=self.state,
                store=self.store,
                hooks=self.hooks,
                role=role,
            )
        return self._toolboxes[role]

    def agent(self, role: str) -> Agent:
        if role not in self._agents:
            self._agents[role] = build_agent(
                role=role,
                config=self.config,
                router=self.router,
                toolbox=self.toolbox(role),
            )
        return self._agents[role]

    def checkpoint(self) -> None:
        """Persist the current state so a run can resume/audit later."""
        self.store.save_state(self.state.task_id, self.state.to_json())
