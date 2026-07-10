"""Tool layer: sandboxed file ops, search, shell, git, linter, web, image.

Tools are plain functions that take a :class:`ToolContext`. The
:class:`~ai_community.tools.toolbox.Toolbox` wires them together and enforces
role scoping + hooks, mirroring how the Cursor agent's tools are gated.
"""

from __future__ import annotations
