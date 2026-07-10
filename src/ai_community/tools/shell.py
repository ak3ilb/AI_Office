"""Shell execution with an allowlist, a destructive-command denylist, and timeouts.

Output (stdout/stderr/exit code) is recorded in state.shell_log so QA can point
to real evidence rather than self-reporting success.
"""

from __future__ import annotations

import shlex
import subprocess
from typing import Dict

from ..errors import HookDenied, ToolError
from .context import ToolContext


def _first_token(command: str) -> str:
    try:
        parts = shlex.split(command)
    except ValueError:
        parts = command.split()
    return parts[0] if parts else ""


def is_destructive(ctx: ToolContext, command: str) -> bool:
    denylist = ctx.config.office.shell_denylist
    return any(bad in command for bad in denylist)


def run_shell(ctx: ToolContext, command: str, cwd: str = "", timeout: int = 60) -> Dict[str, object]:
    """Run an allowlisted command inside the workspace."""
    allowlist = ctx.config.office.shell_allowlist
    token = _first_token(command)
    if allowlist and token not in allowlist:
        raise ToolError(
            f"Command '{token}' is not in the shell allowlist. Allowed: {', '.join(allowlist)}"
        )
    if is_destructive(ctx, command):
        if ctx.config.office.safety.strict_mode:
            raise HookDenied(
                f"Destructive command blocked in strict mode: {command}",
                remediation="Escalate to the user; destructive commands need approval.",
            )

    work_dir = ctx.sandbox.resolve(cwd) if cwd else ctx.sandbox.workspace
    try:
        proc = subprocess.run(
            shlex.split(command),
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        exit_code = proc.returncode
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        exit_code, stdout, stderr = 124, "", f"Timed out after {timeout}s"
    except FileNotFoundError:
        exit_code, stdout, stderr = 127, "", f"Command not found: {token}"

    entry = {
        "command": command,
        "exit_code": exit_code,
        "stdout": stdout[-8000:],
        "stderr": stderr[-4000:],
    }
    ctx.state.shell_log.append(entry)
    ctx.audit("shell", token, f"exit={exit_code}: {command}", approved=True)
    return entry
