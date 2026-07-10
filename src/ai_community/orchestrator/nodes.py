"""Phase nodes. Each is a subagent step with an isolated prompt but shared state.

Tools are invoked deterministically by these nodes (and gated by hooks); the LLM
supplies reasoning/content. This keeps the office runnable even with models that
are weak at free-form tool-calling, while preserving every anti-hallucination
gate.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List

from ..errors import HookDenied, ToolError
from ..hooks import gateguard
from ..hooks.cite_before_claim import filter_findings
from .runtime import Office


def _safe_json(text: str) -> dict:
    """Extract the first JSON object from an LLM response, tolerant of noise."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    return {}


def research_node(office: Office, query: str) -> Dict[str, object]:
    """Researcher: grounded web + codebase research -> research_report.md."""
    office.state.status = "researching"
    state = office.state
    tb = office.toolbox("researcher")
    agent = office.agent("researcher")

    findings: List[Dict[str, str]] = []

    # Web search (best-effort; degrades gracefully if offline).
    results = tb.call("web_search", query=query, max_results=5)
    for r in results:
        if r.get("url"):
            page = tb.call("browse", url=r["url"], goal=query)
            if page.get("text"):
                findings.append({"claim": page["text"][:300], "source": r["url"]})

    # Ask the model to synthesize (grounded only in what we retrieved).
    context = "\n".join(f"- {f['claim']} (source: {f['source']})" for f in findings) or "(no web results)"
    synthesis = agent.run(
        f"Task: {query}\n\nRetrieved sources:\n{context}\n\n"
        "Summarize the key findings for this task. Cite sources. If sources are "
        "empty, say so honestly; do not invent facts."
    )

    findings = filter_findings(state, findings)
    report = f"# Research Report\n\n## Task\n{query}\n\n## Synthesis\n{synthesis}\n\n## Sources\n"
    report += "\n".join(f"- {f['source']}" for f in findings) or "- (none retrieved)"
    state.research_report = report
    tb.call("write_artifact", name="research_report.md", contents=report)
    office.checkpoint()
    return {"report": report, "sources": len(findings)}


def architect_node(office: Office, task: str) -> Dict[str, object]:
    """Architect: read code, propose a cited design -> design.md."""
    office.state.status = "planning"
    state = office.state
    tb = office.toolbox("architect")
    agent = office.agent("architect")

    # Ground in the codebase.
    files = tb.call("glob", pattern="*.py")
    sample = files[:10]
    read_summaries = []
    for f in sample[:5]:
        try:
            content = tb.call("read_file", path=f, limit=60)
            read_summaries.append(f"### {f}\n{content[:500]}")
        except (ToolError, Exception):
            continue

    codebase = "\n\n".join(read_summaries) or "(empty workspace)"
    design = agent.run(
        f"Task: {task}\n\nResearch:\n{state.research_report[:2000]}\n\n"
        f"Existing files (sample):\n{codebase}\n\n"
        "Produce a concise design: approach, exact files to add/modify, and edge "
        "cases. Reference only files that appear above; do not invent paths.",
        json_format=False,
    )
    state.design_doc = design
    # Derive a minimal file plan from workspace + design (best-effort).
    state.file_plan = [{"path": f, "change": "modify"} for f in sample[:3]]
    tb.call("write_artifact", name="design.md", contents=f"# Design\n\n{design}")
    office.checkpoint()
    return {"design": design, "files_considered": len(files)}


def techlead_plan_node(office: Office, task: str) -> Dict[str, object]:
    """TechLead: synthesize the approved-able task plan JSON."""
    state = office.state
    agent = office.agent("tech_lead")
    tb = office.toolbox("tech_lead")

    raw = agent.run(
        f"Task: {task}\n\nDesign:\n{state.design_doc[:2000]}\n\n"
        "Produce a task plan as JSON with keys: goal, constraints (list), "
        "acceptance_criteria (list), subtasks (list of {id, owner, description}), "
        "risks (list).",
        json_format=True,
    )
    plan = _safe_json(raw)
    required = {"goal", "acceptance_criteria", "subtasks"}
    if not plan or not required.issubset(plan.keys()):
        plan = {
            "goal": task,
            "constraints": [],
            "acceptance_criteria": [f"Task addressed: {task}"],
            "subtasks": [
                {"id": "s1", "owner": "developer", "description": task},
                {"id": "s2", "owner": "qa", "description": "Verify with tests/lints"},
            ],
            "risks": [],
        }
    plan["task_id"] = state.task_id
    state.task_plan = plan
    state.acceptance_criteria = list(plan.get("acceptance_criteria", []))
    tb.call("write_artifact", name=f"plans/{state.task_id}.plan.json", contents=json.dumps(plan, indent=2))
    state.status = "awaiting_approval"
    office.checkpoint()
    return plan


def developer_node(office: Office, task: str) -> Dict[str, object]:
    """Developer: gather GateGuard facts, then implement the plan."""
    office.state.status = "building"
    state = office.state
    tb = office.toolbox("developer")
    agent = office.agent("developer")

    # --- GateGuard: gather facts BEFORE the first write ---
    importers = tb.call("grep", pattern=r"import|def |class ", glob_filter="*.py")
    gateguard.submit_facts(
        tb.ctx,
        importers=json.dumps(importers[:20]),
        affected_apis=", ".join(sorted({h["file"] for h in importers})[:10]) or "none",
        user_instruction=task,
    )

    changes: List[dict] = []
    plan_files = state.file_plan or []
    if not plan_files:
        # No specific files -> create a notes file documenting the task.
        target = f"notes_{state.task_id}.md"
        content = agent.run(
            f"Task: {task}\n\nWrite a short markdown note describing the intended "
            "implementation. Do not fabricate code that was not requested."
        )
        try:
            tb.call("write_file", path=target, contents=f"# Task Notes\n\n{content}\n")
            changes.append({"path": target, "op": "create"})
        except (ToolError, HookDenied) as exc:
            state.note(f"developer: {exc}")

    for entry in plan_files:
        path = entry.get("path")
        if not path:
            continue
        try:
            existing = tb.call("read_file", path=path)
        except Exception:
            existing = ""
        suggestion = agent.run(
            f"Task: {task}\n\nFile: {path}\nCurrent content (may be empty):\n{existing[:1500]}\n\n"
            "Propose the minimal change needed. Return ONLY the new full file "
            "content. If no change is needed, return the content unchanged."
        )
        # In dry-run the suggestion is a stub; skip destructive rewrites of real code.
        if suggestion.startswith("[dry-run") or not suggestion.strip():
            state.note(f"developer: skipped {path} (no concrete content)")
            continue
        try:
            if existing:
                # Prefer a targeted patch when possible; else skip to avoid clobbering.
                state.note(f"developer: would patch {path} (patch generation deferred)")
            else:
                tb.call("write_file", path=path, contents=suggestion)
                changes.append({"path": path, "op": "create"})
        except (ToolError, HookDenied) as exc:
            state.note(f"developer: {exc}")

    tb.call("git_diff")
    state.implementation_notes = f"{len(changes)} change(s)"
    office.checkpoint()
    return {"changes": changes}


def qa_node(office: Office, task: str) -> Dict[str, object]:
    """QA: run lints + tests, capture real evidence."""
    office.state.status = "testing"
    state = office.state
    tb = office.toolbox("qa")

    changed = state.files_created + state.files_modified
    lint = tb.call("check_lints", paths=changed) if changed else {"ok": True, "summary": "no changes"}

    # Run tests if a test suite is present in the workspace.
    test_files = tb.call("glob", pattern="test_*.py") + tb.call("glob", pattern="*_test.py")
    if test_files:
        result = tb.call("run_shell", command="python -m pytest -q", timeout=120)
        state.test_command = "python -m pytest -q"
        state.test_exit_code = int(result.get("exit_code", 1))
        state.test_log = (str(result.get("stdout", "")) + str(result.get("stderr", "")))[-4000:]
    else:
        state.test_command = ""
        state.test_exit_code = None
        state.test_log = "" if changed else "no changes to test"

    office.checkpoint()
    return {"lint": lint, "tests": bool(test_files), "exit_code": state.test_exit_code}


def reviewer_node(office: Office, task: str) -> Dict[str, object]:
    """Reviewer: citation-gated review of the diff."""
    office.state.status = "reviewing"
    state = office.state
    tb = office.toolbox("reviewer")
    agent = office.agent("reviewer")
    state.review_round += 1

    diff = tb.call("git_diff") or state.git_diff
    raw = agent.run(
        f"Task: {task}\n\nDiff to review:\n{diff[:4000] or '(no diff)'}\n\n"
        "Return JSON: {verdict: APPROVED|CHANGES_REQUESTED, findings: "
        "[{severity, file, line, issue, failure_mode}]}. Only real, cited issues.",
        json_format=True,
    )
    parsed = _safe_json(raw)
    findings = parsed.get("findings", []) if isinstance(parsed, dict) else []
    findings = office.hooks.gate_review_findings(findings)  # citation gate
    verdict = parsed.get("verdict", "APPROVED") if isinstance(parsed, dict) else "APPROVED"
    if not findings and verdict == "CHANGES_REQUESTED":
        verdict = "APPROVED"  # no citable findings -> nothing actionable
    state.review_feedback = findings
    state.review_verdict = verdict
    office.checkpoint()
    return {"verdict": verdict, "findings": findings}


def delivery_node(office: Office, task: str) -> Dict[str, object]:
    """TechLead: verify-before-done, then assemble the delivery summary."""
    state = office.state
    office.hooks.before_delivery(state)  # may raise HookDenied
    agent = office.agent("tech_lead")

    summary = agent.run(
        f"Task: {task}\n\nChanges: {state.files_created + state.files_modified}\n"
        f"Test exit: {state.test_exit_code}\nReview: {state.review_verdict}\n\n"
        "Write a brief delivery summary referencing only real artifacts."
    )
    state.status = "done"
    office.checkpoint()
    return {
        "summary": summary,
        "files_created": state.files_created,
        "files_modified": state.files_modified,
        "artifacts": state.artifacts,
        "test_exit_code": state.test_exit_code,
        "review_verdict": state.review_verdict,
    }
