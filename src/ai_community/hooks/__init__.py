"""Deterministic hooks — enforcement, not prompt suggestions.

These implement the anti-hallucination gates that mirror how the Cursor agent is
constrained plus ECC's GateGuard fact-forcing.
"""

from __future__ import annotations

from .manager import HookManager

__all__ = ["HookManager"]
