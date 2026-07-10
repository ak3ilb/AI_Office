"""Lint checking after edits (ruff for Python if available, else a syntax check)."""

from __future__ import annotations

import ast
import shutil
import subprocess
from typing import Dict, List

from .context import ToolContext


def check_lints(ctx: ToolContext, paths: List[str]) -> Dict[str, object]:
    """Check the given files. Returns {errors: [...], ok: bool, summary: str}."""
    errors: List[str] = []
    py_files = [p for p in paths if p.endswith(".py")]

    ruff = shutil.which("ruff")
    if ruff and py_files:
        abs_paths = [str(ctx.sandbox.resolve(p)) for p in py_files]
        try:
            proc = subprocess.run(
                [ruff, "check", *abs_paths],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if proc.returncode != 0:
                errors.extend(
                    line for line in proc.stdout.splitlines() if line.strip()
                )
        except subprocess.SubprocessError as exc:  # pragma: no cover
            errors.append(f"ruff failed: {exc}")
    else:
        # Fallback: at least catch Python syntax errors.
        for p in py_files:
            try:
                ast.parse(ctx.sandbox.read(p))
            except SyntaxError as exc:
                errors.append(f"{p}:{exc.lineno}: SyntaxError: {exc.msg}")
            except Exception:  # pragma: no cover - defensive
                continue

    result = {
        "ok": not errors,
        "errors": errors,
        "summary": "clean" if not errors else f"{len(errors)} issue(s)",
    }
    for p in paths:
        ctx.state.lint_results[p] = result["summary"]
    ctx.audit("lint", ",".join(paths), result["summary"])
    return result
