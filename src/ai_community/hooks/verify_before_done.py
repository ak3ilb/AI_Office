"""verify-before-done: delivery is blocked unless tests actually ran and passed."""

from __future__ import annotations

from ..errors import HookDenied
from ..orchestrator.state import TaskState


def check(state: TaskState, require_tests: bool = True) -> None:
    if not require_tests:
        return
    if not state.test_log:
        raise HookDenied(
            "verify-before-done: no test log present.",
            remediation="QA must run the test suite and capture output before delivery.",
        )
    if state.test_exit_code not in (0, None):
        raise HookDenied(
            f"verify-before-done: tests failed (exit={state.test_exit_code}).",
            remediation="Return to the Developer to fix failing tests.",
        )
