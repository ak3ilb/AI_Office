"""citation_gate: reviewer findings need file + line + failure mode, or they drop."""

from __future__ import annotations

from typing import Dict, List


def gate_findings(findings: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """Keep only findings that cite a file, a line, and a failure mode."""
    kept: List[Dict[str, object]] = []
    for f in findings:
        has_file = bool((f.get("file") or "")) if isinstance(f.get("file"), str) else bool(f.get("file"))
        line = f.get("line")
        has_line = isinstance(line, int) and line > 0
        has_failure = bool((f.get("failure_mode") or "").strip()) if isinstance(f.get("failure_mode"), str) else False
        if has_file and has_line and has_failure:
            kept.append(f)
    return kept
