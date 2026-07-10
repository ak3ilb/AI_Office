"""Shared task state passed between agents (LangGraph-style TypedDict, as a dataclass).

This is the single grounded record of the run. Anti-hallucination hooks read
from it: ``files_read`` gates writes, ``web_sources`` gates research claims,
``test_log``/``test_exit_code`` gate delivery.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Set


@dataclass
class TaskState:
    task_id: str
    user_task: str
    mode: str = "plan"  # plan | execute
    status: str = "created"  # researching|planning|building|reviewing|testing|done|blocked

    acceptance_criteria: List[str] = field(default_factory=list)

    # Grounding evidence
    files_read: Set[str] = field(default_factory=set)
    grep_hits: List[Dict[str, Any]] = field(default_factory=list)
    web_sources: List[Dict[str, str]] = field(default_factory=list)

    # Phase artifacts
    research_report: str = ""
    design_doc: str = ""
    file_plan: List[Dict[str, Any]] = field(default_factory=list)
    task_plan: Dict[str, Any] = field(default_factory=dict)
    plan_approved: bool = False

    # Implementation
    implementation_notes: str = ""
    files_created: List[str] = field(default_factory=list)
    files_modified: List[str] = field(default_factory=list)
    files_deleted: List[str] = field(default_factory=list)
    git_diff: str = ""
    shell_log: List[Dict[str, Any]] = field(default_factory=list)

    # Verification
    lint_results: Dict[str, Any] = field(default_factory=dict)
    test_log: str = ""
    test_exit_code: Optional[int] = None
    test_command: str = ""

    # Review loop
    review_feedback: List[Dict[str, Any]] = field(default_factory=list)
    review_round: int = 0
    review_verdict: str = ""

    # Design / media
    generated_images: List[str] = field(default_factory=list)
    browser_screenshots: List[str] = field(default_factory=list)

    # Bookkeeping
    meeting_transcripts: List[Dict[str, Any]] = field(default_factory=list)
    artifacts: Dict[str, str] = field(default_factory=dict)

    # Hook flags
    first_mutation_done: bool = False
    gateguard_facts: Dict[str, Any] = field(default_factory=dict)
    user_approved_delete: bool = False

    log: List[str] = field(default_factory=list)

    # -- helpers -----------------------------------------------------------
    def note(self, message: str) -> None:
        self.log.append(message)

    def add_source(self, url: str, claim: str = "") -> None:
        self.web_sources.append({"url": url, "claim": claim})

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["files_read"] = sorted(self.files_read)
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, default=str)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TaskState":
        data = dict(data)
        if "files_read" in data and isinstance(data["files_read"], list):
            data["files_read"] = set(data["files_read"])
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)
