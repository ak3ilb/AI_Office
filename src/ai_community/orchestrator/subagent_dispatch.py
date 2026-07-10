"""Subagent dispatch — the parent/child pattern (like the Cursor Task tool).

The coordinator dispatches a role node with an isolated instruction. The subagent
reads shared-state *artifacts* (not the parent's reasoning) and returns a
structured result. This isolation is what prevents hallucination cascades.
"""

from __future__ import annotations

from typing import Callable, Dict

from .runtime import Office


class SubagentDispatcher:
    def __init__(self, office: Office) -> None:
        self.office = office

    def dispatch(self, role: str, node: Callable[..., Dict], instruction: str) -> Dict:
        self.office.state.note(f"dispatch -> {role}: {instruction[:80]}")
        result = node(self.office, instruction)
        self.office.state.meeting_transcripts.append(
            {"role": role, "instruction": instruction, "result_keys": list(result.keys())}
        )
        return result
