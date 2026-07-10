"""The Toolbox: the single gate through which agents touch the world.

Every call goes through :meth:`Toolbox.call`, which:
  1. enforces role tool-scoping (a Reviewer cannot write files),
  2. runs pre-hooks (read-before-write, GateGuard, delete approval),
  3. dispatches to the tool function,
  4. runs the post-edit pipeline (lint) and post-hooks.

This mirrors how the Cursor agent's tools are gated, but here the gates are
deterministic Python so local LLMs cannot skip them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List

from ..config import AppConfig
from ..errors import RoleScopeError
from ..hooks.manager import HookManager
from ..memory.store import MemoryStore
from ..orchestrator.state import TaskState
from . import filesystem, git, image, linter, search, shell, web
from .context import ToolContext
from .sandbox import Sandbox

# Logical tool name -> which config tool key authorizes it.
# (git_* all authorized by "git"; web_* by their own names.)
_TOOL_AUTH = {
    "read_file": "read_file",
    "grep": "grep",
    "glob": "glob",
    "write_file": "write_file",
    "patch_file": "patch_file",
    "delete_file": "delete_file",
    "run_shell": "run_shell",
    "check_lints": "check_lints",
    "git_status": "git",
    "git_diff": "git",
    "git_commit": "git",
    "web_search": "web_search",
    "browse": "browse",
    "crawl": "crawl",
    "generate_image": "generate_image",
    "write_artifact": "write_artifact",
}


class Toolbox:
    def __init__(
        self,
        config: AppConfig,
        state: TaskState,
        store: MemoryStore,
        hooks: HookManager,
        role: str,
    ) -> None:
        self.config = config
        self.state = state
        self.store = store
        self.hooks = hooks
        self.role = role
        self.sandbox = Sandbox(
            workspace=config.office.workspace_path,
            protected_paths=config.office.safety.protected_paths,
            max_bytes=config.office.safety.max_file_bytes,
            project_root=config.project_root,
        )
        self.ctx = ToolContext(
            config=config, state=state, sandbox=self.sandbox, store=store, role=role
        )
        self._registry: Dict[str, Callable[..., Any]] = {
            "read_file": lambda **k: filesystem.read_file(self.ctx, **k),
            "write_file": lambda **k: filesystem.write_file(self.ctx, **k),
            "patch_file": lambda **k: filesystem.patch_file(self.ctx, **k),
            "delete_file": lambda **k: filesystem.delete_file(self.ctx, **k),
            "grep": lambda **k: search.grep(self.ctx, **k),
            "glob": lambda **k: search.glob(self.ctx, **k),
            "run_shell": lambda **k: shell.run_shell(self.ctx, **k),
            "check_lints": lambda **k: linter.check_lints(self.ctx, **k),
            "git_status": lambda **k: git.git_status(self.ctx, **k),
            "git_diff": lambda **k: git.git_diff(self.ctx, **k),
            "git_commit": lambda **k: git.git_commit(self.ctx, **k),
            "web_search": lambda **k: web.web_search(self.ctx, **k),
            "browse": lambda **k: web.browse(self.ctx, **k),
            "crawl": lambda **k: web.crawl(self.ctx, **k),
            "generate_image": lambda **k: image.generate_image(self.ctx, **k),
            "write_artifact": lambda **k: self._write_artifact(**k),
        }

    # -- scope -------------------------------------------------------------
    def allowed_tools(self) -> List[str]:
        role_cfg = self.config.office.roles.get(self.role)
        return role_cfg.tools if role_cfg else []

    def _authorized(self, tool_name: str) -> bool:
        auth_key = _TOOL_AUTH.get(tool_name, tool_name)
        return auth_key in self.allowed_tools()

    # -- dispatch ----------------------------------------------------------
    def call(self, tool_name: str, **kwargs: Any) -> Any:
        if tool_name not in self._registry:
            raise RoleScopeError(f"Unknown tool: {tool_name}")
        if not self._authorized(tool_name):
            raise RoleScopeError(
                f"Role '{self.role}' is not allowed to use '{tool_name}'. "
                f"Allowed: {', '.join(self.allowed_tools())}"
            )

        self.hooks.before_tool(self.ctx, tool_name, kwargs)
        result = self._registry[tool_name](**kwargs)

        if tool_name in {"write_file", "patch_file"} and self.hooks.enabled("post_edit_lint"):
            self._post_edit_lint(kwargs.get("path"))

        self.hooks.after_tool(self.ctx, tool_name, result)
        return result

    def _post_edit_lint(self, path: Any) -> None:
        if not path or not str(path).endswith(".py"):
            return
        if "check_lints" not in self._registry:
            return
        result = linter.check_lints(self.ctx, [str(path)])
        if not result.get("ok") and self.config.office.safety.block_on_lint:
            self.state.note(f"Lint issues after editing {path}: {result.get('summary')}")

    # -- artifacts (outside the workspace sandbox) -------------------------
    def _write_artifact(self, name: str, contents: str) -> str:
        artifacts_dir = self.config.office.artifacts_path
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        out = artifacts_dir / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(contents, encoding="utf-8")
        rel = str(Path(self.config.office.artifacts_dir) / name)
        self.state.artifacts[name] = rel
        self.ctx.audit("artifact", rel, f"{len(contents)} bytes", approved=True)
        return rel
