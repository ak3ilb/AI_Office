"""Shared pytest fixtures: a temp project with config, workspace, and store."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from ai_community.config import load_config
from ai_community.llm.router import LLMRouter
from ai_community.memory.store import MemoryStore
from ai_community.orchestrator.runtime import Office
from ai_community.orchestrator.state import TaskState

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def temp_project(tmp_path: Path) -> Path:
    """Copy config + agents + rules into a temp dir with an isolated workspace."""
    for name in ["config", "agents", "rules", "skills", "hooks", "AGENTS.md"]:
        src = PROJECT_ROOT / name
        dst = tmp_path / name
        if src.is_dir():
            shutil.copytree(src, dst)
        elif src.is_file():
            shutil.copy(src, dst)
    (tmp_path / "workspace").mkdir(exist_ok=True)
    (tmp_path / "workspace" / "README.md").write_text("# Temp workspace\n")
    (tmp_path / "artifacts").mkdir(exist_ok=True)
    (tmp_path / "memory").mkdir(exist_ok=True)
    return tmp_path


@pytest.fixture()
def config(temp_project: Path):
    return load_config(temp_project)


@pytest.fixture()
def store(config):
    s = MemoryStore(config.office.memory_path / "office.db")
    yield s
    s.close()


@pytest.fixture()
def office(config, store):
    state = TaskState(task_id="testtask01", user_task="test task", mode="execute")
    config.office.mode = "execute"
    router = LLMRouter(config, dry_run=True)
    return Office(config, store, router, state)
