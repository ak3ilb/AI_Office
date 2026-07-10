"""End-to-end pipeline smoke tests using the offline dry-run backend."""

from __future__ import annotations

from ai_community.config import load_config
from ai_community.llm.router import LLMRouter
from ai_community.memory.store import MemoryStore
from ai_community.orchestrator.coordinator import Coordinator


def _coordinator(temp_project):
    config = load_config(temp_project)
    store = MemoryStore(config.office.memory_path / "office.db")
    router = LLMRouter(config, dry_run=True)
    return Coordinator(config, store, router), store


def test_plan_produces_task_plan(temp_project):
    coord, store = _coordinator(temp_project)
    result = coord.plan("add a health check endpoint")
    plan = result["plan"]
    assert "goal" in plan
    assert "acceptance_criteria" in plan
    # A plan artifact was written.
    task_row = store.get_task(result["task_id"])
    assert task_row["status"] == "awaiting_approval"


def test_execute_completes_or_blocks_cleanly(temp_project):
    coord, store = _coordinator(temp_project)
    planned = coord.plan("document the project setup")
    tid = planned["task_id"]
    result = coord.execute(tid, auto_approve=True)
    # Either it delivered, or it was blocked by a hook -- both are valid, defined outcomes.
    assert result["task_id"] == tid
    assert ("summary" in result) or result.get("blocked")


def test_dry_run_router_available(temp_project):
    config = load_config(temp_project)
    router = LLMRouter(config, dry_run=True)
    assert router.available()
    assert router.complete("developer", "hello").startswith("[dry-run")
