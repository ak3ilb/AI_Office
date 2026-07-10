"""Composes hooks by profile and applies them at the right trigger points."""

from __future__ import annotations

from typing import Dict, List

from ..config import AppConfig
from ..errors import HookDenied
from ..orchestrator.state import TaskState
from ..tools.context import ToolContext
from . import citation_gate, gateguard, read_before_write, verify_before_done

# Profile -> active hook names (kept in sync with hooks/office_hooks.yaml).
_PROFILES: Dict[str, set] = {
    "minimal": set(),
    "standard": {"cite_before_claim", "citation_gate"},
    "strict": {
        "read_before_write",
        "gateguard",
        "cite_before_claim",
        "citation_gate",
        "verify_before_done",
        "post_edit_lint",
        "delete_approval",
    },
}

# File suffixes considered executable code (a test log is required for these).
_CODE_SUFFIXES = (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb", ".c", ".cpp")

# Tools that mutate the workspace (subject to GateGuard on first use).
_MUTATING_TOOLS = {"write_file", "patch_file", "delete_file", "run_shell"}
# Tools that edit existing files (subject to read-before-write).
_EDIT_TOOLS = {"patch_file"}


class HookManager:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        profile = config.office.ecc_hook_profile
        self.active = _PROFILES.get(profile, _PROFILES["strict"])

    def enabled(self, hook: str) -> bool:
        return hook in self.active

    # -- tool-invocation gates --------------------------------------------
    def before_tool(self, ctx: ToolContext, tool_name: str, kwargs: dict) -> None:
        if tool_name in _EDIT_TOOLS and self.enabled("read_before_write"):
            path = kwargs.get("path")
            if path:
                read_before_write.check(ctx, path)

        if tool_name == "delete_file" and self.enabled("delete_approval"):
            strict = self.config.office.safety.strict_mode
            if strict and not ctx.state.user_approved_delete:
                raise HookDenied(
                    f"delete_approval: deleting '{kwargs.get('path')}' needs approval.",
                    remediation="Re-run with approval (ai-office approve-delete) or disable strict_mode.",
                )

        if tool_name in _MUTATING_TOOLS and self.enabled("gateguard"):
            if ctx.role == "developer":
                gateguard.check(ctx)

    def after_tool(self, ctx: ToolContext, tool_name: str, result: object) -> None:
        # Mark first mutation complete once a mutating tool has run successfully.
        if tool_name in _MUTATING_TOOLS and ctx.role == "developer":
            ctx.state.first_mutation_done = True

    # -- agent-output gates ------------------------------------------------
    def gate_review_findings(self, findings: List[dict]) -> List[dict]:
        if not self.enabled("citation_gate"):
            return findings
        return citation_gate.gate_findings(findings)

    def before_delivery(self, state: TaskState) -> None:
        if self.enabled("verify_before_done"):
            # Only require a test log when actual *code* changed (not docs/config).
            changed = state.files_created + state.files_modified
            require = any(p.endswith(_CODE_SUFFIXES) for p in changed)
            verify_before_done.check(state, require_tests=require)
