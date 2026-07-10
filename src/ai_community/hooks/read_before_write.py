"""read-before-write: cannot patch a file that was not read this session."""

from __future__ import annotations

from ..errors import HookDenied
from ..tools.context import ToolContext


def check(ctx: ToolContext, path: str) -> None:
    resolved = str(ctx.sandbox.resolve(path))
    if resolved not in ctx.state.files_read:
        raise HookDenied(
            f"read-before-write: '{path}' has not been read this session.",
            remediation=f"Call read_file('{path}') (or grep it) before editing.",
        )
