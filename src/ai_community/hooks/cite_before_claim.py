"""cite-before-claim: research findings must map to a recorded source."""

from __future__ import annotations

from typing import Dict, List

from ..orchestrator.state import TaskState


def filter_findings(state: TaskState, findings: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Drop findings that have no source. Returns the kept findings."""
    kept = []
    for f in findings:
        source = (f.get("source") or "").strip()
        if source:
            kept.append(f)
    return kept


def has_any_source(state: TaskState) -> bool:
    return bool(state.web_sources) or bool(state.grep_hits)
