"""Search tools: grep (ripgrep if available, else pure-Python) and glob."""

from __future__ import annotations

import fnmatch
import re
import shutil
import subprocess
from typing import List, Optional

from .context import ToolContext

_MAX_RESULTS = 200


def glob(ctx: ToolContext, pattern: str) -> List[str]:
    """Return workspace-relative paths matching a glob pattern."""
    root = ctx.sandbox.workspace
    matches = [ctx.sandbox.rel(p) for p in root.rglob("*") if p.is_file()]
    result = [m for m in matches if fnmatch.fnmatch(m, pattern) or fnmatch.fnmatch("/" + m, pattern)]
    result = sorted(result)[:_MAX_RESULTS]
    ctx.audit("glob", pattern, f"{len(result)} matches")
    return result


def grep(ctx: ToolContext, pattern: str, path: Optional[str] = None, glob_filter: Optional[str] = None) -> List[dict]:
    """Search file contents for a regex. Records hits in state.grep_hits."""
    search_root = ctx.sandbox.resolve(path) if path else ctx.sandbox.workspace
    hits: List[dict] = []

    rg = shutil.which("rg")
    if rg:
        cmd = [rg, "--line-number", "--no-heading", "--color=never", pattern, str(search_root)]
        if glob_filter:
            cmd[1:1] = ["--glob", glob_filter]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            for line in proc.stdout.splitlines()[:_MAX_RESULTS]:
                parts = line.split(":", 2)
                if len(parts) == 3:
                    fpath, lineno, text = parts
                    hits.append({"file": _rel(ctx, fpath), "line": int(lineno), "text": text.strip()})
        except (subprocess.SubprocessError, ValueError):
            hits = _py_grep(ctx, pattern, search_root, glob_filter)
    else:
        hits = _py_grep(ctx, pattern, search_root, glob_filter)

    ctx.state.grep_hits.extend(hits)
    ctx.audit("grep", pattern, f"{len(hits)} hits")
    return hits


def _py_grep(ctx: ToolContext, pattern: str, search_root, glob_filter: Optional[str]) -> List[dict]:
    try:
        regex = re.compile(pattern)
    except re.error:
        regex = re.compile(re.escape(pattern))
    hits: List[dict] = []
    files = [search_root] if search_root.is_file() else [p for p in search_root.rglob("*") if p.is_file()]
    for fpath in files:
        rel = ctx.sandbox.rel(fpath)
        if glob_filter and not fnmatch.fnmatch(rel, glob_filter):
            continue
        try:
            for i, line in enumerate(fpath.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if regex.search(line):
                    hits.append({"file": rel, "line": i, "text": line.strip()})
                    if len(hits) >= _MAX_RESULTS:
                        return hits
        except OSError:
            continue
    return hits


def _rel(ctx: ToolContext, absolute: str) -> str:
    from pathlib import Path

    try:
        return ctx.sandbox.rel(Path(absolute))
    except Exception:  # pragma: no cover - defensive
        return absolute
