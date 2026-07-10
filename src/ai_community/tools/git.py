"""Minimal git helpers scoped to the workspace (diff, status, commit)."""

from __future__ import annotations

import subprocess
from typing import Optional

from .context import ToolContext


def _git(ctx: ToolContext, *args: str, timeout: int = 30) -> str:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(ctx.sandbox.workspace),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.stdout if proc.returncode == 0 else (proc.stderr or proc.stdout)
    except (subprocess.SubprocessError, FileNotFoundError) as exc:
        return f"[git unavailable: {exc}]"


def git_status(ctx: ToolContext) -> str:
    out = _git(ctx, "status", "--short")
    ctx.audit("git", "status")
    return out


def git_diff(ctx: ToolContext, path: Optional[str] = None) -> str:
    args = ["diff"]
    if path:
        args.append(path)
    out = _git(ctx, *args)
    ctx.state.git_diff = out
    ctx.audit("git", path or "", "diff")
    return out


def git_commit(ctx: ToolContext, message: str) -> str:
    _git(ctx, "add", "-A")
    out = _git(ctx, "commit", "-m", message)
    ctx.audit("git", "", f"commit: {message}", approved=True)
    return out
