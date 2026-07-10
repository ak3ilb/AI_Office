"""Anti-hallucination hook tests: read-before-write, GateGuard, citation gate, scope."""

from __future__ import annotations

import pytest

from ai_community.errors import HookDenied, RoleScopeError
from ai_community.hooks import gateguard
from ai_community.hooks.citation_gate import gate_findings


def test_read_before_write_blocks_patch(office):
    tb = office.toolbox("developer")
    # Satisfy GateGuard so we can isolate the read-before-write behavior.
    gateguard.submit_facts(tb.ctx, importers="none", affected_apis="none", user_instruction="edit a.py")
    tb.call("write_file", path="a.py", contents="x = 1\n")
    # write_file records the file as read; patch after read is allowed
    out = tb.call("patch_file", path="a.py", old_string="x = 1", new_string="x = 2")
    assert "Patched" in out


def test_patch_unread_file_denied(office):
    # Create a file directly on disk so it exists but was never read via a tool.
    (office.config.office.workspace_path / "b.py").write_text("y = 1\n")
    tb = office.toolbox("developer")
    with pytest.raises(HookDenied):
        tb.call("patch_file", path="b.py", old_string="y = 1", new_string="y = 2")


def test_gateguard_blocks_first_write_without_facts(office):
    # Fresh developer, no facts submitted -> first mutation denied.
    office.state.first_mutation_done = False
    office.state.gateguard_facts = {}
    tb = office.toolbox("developer")
    with pytest.raises(HookDenied):
        tb.call("write_file", path="c.py", contents="z = 1\n")


def test_gateguard_allows_after_facts(office):
    office.state.first_mutation_done = False
    office.state.gateguard_facts = {}
    tb = office.toolbox("developer")
    gateguard.submit_facts(
        tb.ctx, importers="none", affected_apis="none", user_instruction="add c.py"
    )
    out = tb.call("write_file", path="c.py", contents="z = 1\n")
    assert "Created" in out


def test_reviewer_cannot_write(office):
    tb = office.toolbox("reviewer")
    with pytest.raises(RoleScopeError):
        tb.call("write_file", path="d.py", contents="nope\n")


def test_researcher_cannot_write(office):
    tb = office.toolbox("researcher")
    with pytest.raises(RoleScopeError):
        tb.call("patch_file", path="README.md", old_string="a", new_string="b")


def test_citation_gate_drops_uncited_findings():
    findings = [
        {"file": "x.py", "line": 10, "failure_mode": "crash on None"},
        {"file": "y.py", "issue": "vague"},  # no line, no failure_mode
        {"file": "", "line": 0, "failure_mode": ""},
    ]
    kept = gate_findings(findings)
    assert len(kept) == 1
    assert kept[0]["file"] == "x.py"
