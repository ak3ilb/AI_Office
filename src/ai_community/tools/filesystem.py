"""File operations mirroring the Cursor Read/Write/StrReplace/Delete tools.

Each function records grounding evidence into state and an entry into the audit
trail. Hook enforcement (read-before-write, gateguard, delete approval) happens
in :mod:`ai_community.tools.toolbox` before these run.
"""

from __future__ import annotations

import difflib
from typing import Optional

from ..errors import ToolError
from .context import ToolContext


def read_file(ctx: ToolContext, path: str, offset: int = 1, limit: Optional[int] = None) -> str:
    """Read a file (optionally a line range). Records the path in files_read."""
    content = ctx.sandbox.read(path)
    resolved = ctx.sandbox.resolve(path)
    ctx.state.files_read.add(str(resolved))

    lines = content.splitlines()
    if offset > 1 or limit is not None:
        start = max(offset - 1, 0)
        end = start + limit if limit is not None else len(lines)
        lines = lines[start:end]
        shown = "\n".join(lines)
    else:
        shown = content

    ctx.audit("read", ctx.sandbox.rel(resolved), f"{len(content.splitlines())} lines")
    return shown


def write_file(ctx: ToolContext, path: str, contents: str) -> str:
    """Create a NEW file. Fails if the file already exists (use patch_file)."""
    if ctx.sandbox.exists(path):
        raise ToolError(
            f"File already exists: {path}. Use patch_file to edit existing files."
        )
    resolved = ctx.sandbox.write(path, contents)
    rel = ctx.sandbox.rel(resolved)
    ctx.state.files_created.append(rel)
    ctx.state.files_read.add(str(resolved))  # we know its contents now
    ctx.audit("write", rel, f"created, {len(contents.encode('utf-8'))} bytes", approved=True)
    return f"Created {rel} ({len(contents.splitlines())} lines)"


def patch_file(ctx: ToolContext, path: str, old_string: str, new_string: str) -> str:
    """Edit an existing file by exact string replacement (minimal diff)."""
    content = ctx.sandbox.read(path)
    if old_string not in content:
        raise ToolError(
            "old_string not found in file. Re-read the file; do not guess its "
            "contents."
        )
    occurrences = content.count(old_string)
    if occurrences > 1:
        raise ToolError(
            f"old_string matches {occurrences} times. Provide more surrounding "
            "context to make it unique."
        )
    new_content = content.replace(old_string, new_string, 1)
    resolved = ctx.sandbox.write(path, new_content)
    rel = ctx.sandbox.rel(resolved)
    if rel not in ctx.state.files_modified:
        ctx.state.files_modified.append(rel)

    diff = "\n".join(
        difflib.unified_diff(
            content.splitlines(),
            new_content.splitlines(),
            fromfile=f"a/{rel}",
            tofile=f"b/{rel}",
            lineterm="",
        )
    )
    changed = sum(1 for line in diff.splitlines() if line and line[0] in "+-" and not line.startswith(("+++", "---")))
    ctx.audit("patch", rel, f"{changed} lines changed", approved=True)
    return f"Patched {rel} ({changed} changed lines)\n{diff}"


def delete_file(ctx: ToolContext, path: str, reason: str = "") -> str:
    """Delete a file. Approval + protected-path checks happen in the toolbox."""
    resolved = ctx.sandbox.delete(path)
    rel = ctx.sandbox.rel(resolved)
    ctx.state.files_deleted.append(rel)
    ctx.audit("delete", rel, reason or "deleted", approved=True)
    return f"Deleted {rel}"
