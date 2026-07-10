"""TechLead coordinator — the parent agent that runs the workflow.

Plan mode (read-only): research -> architect -> task plan -> await approval.
Execute mode (write allowed): developer <-> reviewer loop -> QA -> delivery.

Mirrors the Cursor Plan/Agent split and the coordinator+subagent structure.
"""

from __future__ import annotations

from typing import Dict, Optional

from ..config import AppConfig
from ..errors import HookDenied
from ..llm.router import LLMRouter
from ..memory.store import MemoryStore
from . import nodes
from .runtime import Office
from .state import TaskState
from .subagent_dispatch import SubagentDispatcher


class Coordinator:
    def __init__(
        self,
        config: AppConfig,
        store: MemoryStore,
        router: LLMRouter,
    ) -> None:
        self.config = config
        self.store = store
        self.router = router

    def _office(self, state: TaskState) -> Office:
        return Office(self.config, self.store, self.router, state)

    # -- PLAN --------------------------------------------------------------
    def plan(self, task: str, task_id: Optional[str] = None) -> Dict:
        tid = task_id or self.store.create_task(task, "plan")
        state = TaskState(task_id=tid, user_task=task, mode="plan")
        office = self._office(state)
        dispatcher = SubagentDispatcher(office)

        dispatcher.dispatch("researcher", nodes.research_node, task)
        dispatcher.dispatch("architect", nodes.architect_node, task)
        plan = nodes.techlead_plan_node(office, task)

        self.store.update_task_status(tid, "awaiting_approval")
        return {"task_id": tid, "plan": plan, "state": state}

    # -- EXECUTE -----------------------------------------------------------
    def execute(self, task_id: str, auto_approve: bool = False) -> Dict:
        loaded = self.store.load_state(task_id)
        task_row = self.store.get_task(task_id)
        if loaded is None or task_row is None:
            raise ValueError(f"No plan found for task {task_id}. Run 'ai-office plan' first.")

        state = TaskState.from_dict(loaded)
        state.mode = "execute"
        state.plan_approved = True
        task = task_row["description"]

        # Switch office into execute mode.
        self.config.office.mode = "execute"
        office = self._office(state)
        dispatcher = SubagentDispatcher(office)

        max_rounds = self.config.office.limits.max_review_rounds
        result: Dict = {}
        for _ in range(max_rounds):
            dispatcher.dispatch("developer", nodes.developer_node, task)
            dispatcher.dispatch("qa", nodes.qa_node, task)
            review = dispatcher.dispatch("reviewer", nodes.reviewer_node, task)
            tests_ok = state.test_exit_code in (0, None)
            if review.get("verdict") == "APPROVED" and tests_ok:
                break

        try:
            result = nodes.delivery_node(office, task)
            self.store.update_task_status(task_id, "done")
        except HookDenied as exc:
            state.status = "blocked"
            office.checkpoint()
            self.store.update_task_status(task_id, "blocked")
            result = {"blocked": True, "reason": str(exc), "remediation": exc.remediation}

        result["task_id"] = task_id
        result["state"] = state
        return result

    # -- RUN (plan + auto-approve + execute) -------------------------------
    def run(self, task: str, auto_approve: bool = False) -> Dict:
        planned = self.plan(task)
        tid = planned["task_id"]
        if not auto_approve:
            return planned
        return self.execute(tid, auto_approve=True)
